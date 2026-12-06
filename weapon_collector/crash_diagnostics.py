"""Local, bounded diagnostics. No network, raw logs, or memory dumps in reports."""
from contextlib import contextmanager
from functools import lru_cache

from itertools import islice
import json
from os import getpid, replace
from pathlib import Path
import re
import struct
import time

LIMIT = 32
SIZE = 32 * 1024
OPERATIONS = frozenset(('inspect.open','inspect.preview','inspect.install','inspect.restore','salvage.bulk','salvage.single','wishlist.toggle'))
MARKS = frozenset(('movie.inspect','movie.compare','movie.complete','preview.build','preview.ready','install.commit','install.committed','salvage.commit','salvage.committed','window.focus_lost','window.focus_restored'))
CLASSES = frozenset(('ArithmeticError','AssertionError','AttributeError','IndexError','KeyError','OSError','PermissionError','ReferenceError','RuntimeError','TypeError','ValueError'))
MODES = frozenset(('solo','host','guest','unknown'))
VERSION = re.compile(r'[0-9]{1,9}(?:\.[0-9]{1,9}){1,4}\Z')
NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]{0,62}\Z')
CODE = re.compile(r'0x[0-9A-F]{8}\Z')
STATUSES = frozenset(('python_error','interrupted','native_crash'))


def version_number(value):
    if isinstance(value,tuple) and all(type(x) is int for x in value):
        value='.'.join(map(str,value))
    if not isinstance(value,str):return None
    found=re.match(r'\s*(?:(?:py)?unrealsdk\s+)?v?(\d{1,9}(?:\.\d{1,9}){1,4})(?=$|\s|[+(-])',value,re.I)
    return found[1] if found else None


@lru_cache(maxsize=1)
def windows_game_version(executable):
    """Read only the fixed version fields from the actual game executable."""
    try:
        from ctypes import (WinDLL, POINTER, byref, create_string_buffer,
                            c_void_p, c_wchar_p, c_uint, c_uint32, c_uint16, cast, wstring_at)
        lib=WinDLL('version.dll')
        size_fn=lib.GetFileVersionInfoSizeW; size_fn.argtypes=(c_wchar_p,POINTER(c_uint32)); size_fn.restype=c_uint32
        read_fn=lib.GetFileVersionInfoW; read_fn.argtypes=(c_wchar_p,c_uint32,c_uint32,c_void_p); read_fn.restype=c_uint32
        query=lib.VerQueryValueW; query.argtypes=(c_void_p,c_wchar_p,POINTER(c_void_p),POINTER(c_uint)); query.restype=c_uint32
        path=str(executable); handle=c_uint32(); size=size_fn(path,byref(handle))
        if not 52<=size<=1024*1024:return None
        buf=create_string_buffer(size)
        if not read_fn(path,0,size,buf):return None
        ptr,n=c_void_p(),c_uint()
        translations=[]
        if query(buf,'\\VarFileInfo\\Translation',byref(ptr),byref(n)) and ptr.value and 4<=n.value<=128:
            vals=cast(ptr,POINTER(c_uint16*(n.value//2))).contents
            translations=list(zip(vals[::2],vals[1::2]))
        for language,codepage in translations:
            key=f'\\StringFileInfo\\{language:04X}{codepage:04X}\\FileVersion'
            if query(buf,key,byref(ptr),byref(n)) and ptr.value and 0<n.value<=96:
                version=wstring_at(ptr,n.value).rstrip('\0').strip()
                if VERSION.fullmatch(version):return version
        if not query(buf,'\\',byref(ptr),byref(n)) or n.value<52 or not ptr.value:return None
        signature,_,hi,lo=cast(ptr,POINTER(c_uint32*4)).contents
        if signature!=0xFEEF04BD:return None
        return '.'.join(map(str,(hi>>16,hi&65535,lo>>16,lo&65535)))
    except (OSError,ValueError,TypeError,ImportError,AttributeError):
        return None


def _dump_header(path):
    with path.open('rb') as f:
        magic, _, count, offset, _, when, _ = struct.unpack('<4sIIIIIQ',f.read(32))
        if magic != b'MDMP' or not 1<=count<=128 or offset<32:
            return None
        f.seek(offset)
        dirs = list(struct.iter_unpack('<III',f.read(count*12)))
        if len(dirs)!=count:
            return None
        pid = code = None
        for kind, size, offset in dirs:
            if kind not in (6,15) or size<12 or offset<32:
                continue
            f.seek(offset)
            a,b,c = struct.unpack('<III',f.read(12))
            if kind==15 and a>=12 and b&1:
                pid = c
            if kind==6:
                code = c
        return (pid,when,code) if pid and code else None


def match_native_dump(directories, pid, started, ended):
    """Use only timestamp, PID and exception code, never copy or decode memory streams."""
    best = None
    for folder in directories:
        try:
            paths = [p for p in islice(Path(folder).iterdir(),4096)
                     if p.suffix.casefold() in ('.mdmp','.dmp') and not p.is_symlink()]
            candidates = []
            for p in paths:
                try:
                    mtime = p.stat().st_mtime
                    if started-2<=mtime<=ended+120:
                        candidates.append((mtime,p))
                except OSError:
                    pass
            for _,p in sorted(candidates,reverse=True)[:64]:
                try:
                    row = _dump_header(p)
                except (OSError,ValueError,struct.error):
                    continue
                if row and row[0]==pid and started<=row[1]<=ended and (best is None or row[1]>best[1]):
                    best=row
        except OSError:
            continue
    return f'0x{best[2]:08X}' if best else None


def _env(obj):
    if not isinstance(obj,dict):return {}
    out = {}
    for key in ('mod','sdk','game_build','python'):
        val = obj.get(key)
        if isinstance(val,str) and VERSION.fullmatch(val):out[key]=val
    if obj.get('game')=='BL2':out['game']='BL2'
    mode=obj.get('mode')
    if isinstance(mode,str) and mode in MODES:out['mode']=mode
    return out


def _events(seq):
    if not isinstance(seq,list):return []
    result=[]
    for e in seq[-LIMIT:]:
        if not isinstance(e,dict):continue
        event, phase, seconds = e.get('event'),e.get('phase'),e.get('t')
        if not isinstance(event,str) or not isinstance(phase,str) or type(seconds) is not int or not 0<=seconds<32_000_000:continue
        if not ((event in OPERATIONS and phase in ('begin','end','error')) or (event in MARKS and phase=='mark')):continue
        row={'event':event,'phase':phase,'t':seconds}
        err=e.get('error')
        if phase=='error' and isinstance(err,str):row['error']=err if err in CLASSES else 'Exception'
        frame=e.get('frame')
        if phase=='error' and isinstance(frame,list) and len(frame)==3 and type(frame[-1]) is int and 0<frame[-1]<1000000 and all(isinstance(x,str) and NAME.fullmatch(x) for x in frame[:2]):
            row['frame']=frame
        result.append(row)
    return result


def _read(path):
    try:
        with path.open('rb') as f:
            b=f.read(SIZE+1)
        v=json.loads(b) if len(b)<=SIZE else None
        return v if isinstance(v,dict) and v.get('schema')==1 else None
    except (OSError,ValueError,UnicodeError,RecursionError):
        return None


def _atomic(path,data):
    temp=path.with_suffix(path.suffix+'.tmp')
    with temp.open('wb') as f:f.write(data)
    replace(temp,path)


def _write(path,obj):
    _atomic(path,(json.dumps(obj,ensure_ascii=True,separators=(',',':'))+'\n').encode('ascii'))


class Journal:
    def __init__(self, directory, *, crash_dirs=(), pid=None, clock=time.time):
        self.directory=Path(directory)
        self.crash_dirs=tuple(crash_dirs)
        self.pid=getpid() if pid is None else pid
        self.clock=clock
        self.state=None
        self._active=[]
        self.file=self.directory/'session.json'
        self.previous=self.directory/'last_report.json'
        self.export_file=self.directory/'WeaponCollector-report.txt'

    def configure(self, enabled, info=None):
        if not enabled:
            self.close()
            return
        if self.state is not None:return
        try:
            self.directory.mkdir(parents=True,exist_ok=True)
            prior=_read(self.file)
            if prior:
                self._archive(prior)
            self.state={'schema':1,'pid':self.pid,'started':int(self.clock()),'clean':False,
                        'environment':_env(info),'events':[],'pending':[]}
            self._save()
        except (OSError,ValueError,TypeError):
            self.state=None

    def _save(self):
        if self.state is not None:_write(self.file,self.state)

    def environment(self,mode):
        if self.state is not None and isinstance(mode,str) and mode in MODES:
            self.state['environment']['mode']=mode

    def record(self,event,phase,exc=None):
        if self.state is None or not isinstance(event,str):return
        if not ((event in OPERATIONS and phase in ('begin','end','error')) or (event in MARKS and phase=='mark')):return
        try:
            row={'event':event,'phase':phase,'t':max(0,int(self.clock())-self.state['started'])}
            if phase=='begin':self._active.append(event)
            elif phase in ('end','error') and event in self._active:
                i=len(self._active)-1-self._active[::-1].index(event);self._active.pop(i)
            if exc is not None:
                kind=type(exc).__name__
                row['error']=kind if kind in CLASSES else 'Exception'
                tb=exc.__traceback__
                while tb:
                    frame=tb.tb_frame; name=frame.f_globals.get('__name__','')
                    module=name.rsplit('.',1)[-1]; func=frame.f_code.co_name
                    if name.startswith('weapon_collector') and NAME.fullmatch(module) and NAME.fullmatch(func):
                        row['frame']=[module,func,tb.tb_lineno]
                    tb=tb.tb_next
            self.state['pending']=self._active[-8:]
            self.state['events']=(self.state['events']+[row])[-LIMIT:]
            self._save()
        except (OSError,ValueError,TypeError):
            pass

    def mark(self,event):self.record(event,'mark')

    @contextmanager
    def operation(self,event):
        if self.state is None:
            yield
            return
        self.record(event,'begin')
        try:
            yield
        except Exception as exc:
            self.record(event,'error',exc)
            raise
        else:
            self.record(event,'end')

    def close(self):
        if self.state is None:return
        try:
            self.state['clean']=True; self._save()
        except OSError:
            pass
        self.state=None; self._active.clear()

    def _report(self,state, *, native=False):
        if not state:return None
        env=_env(state.get('environment'))
        events=_events(state.get('events'))
        code=None
        pid, started = state.get('pid'),state.get('started')
        if native and events and type(pid) is int and type(started) is int and 0<started<=int(self.clock()):
            code=match_native_dump(self.crash_dirs,pid,started,int(self.clock()))
        pending=state.get('pending')
        if code:
            kind='native_crash'
        elif native and state.get('clean') is False and isinstance(pending,list) and any(isinstance(v,str) and v in OPERATIONS for v in pending):
            kind='interrupted'
        elif any(e['phase']=='error' for e in events):
            kind='python_error'
        else:
            return None
        row={'schema':1,'classification':kind,'environment':env,'events':events}
        if code:row['exception_code']=code
        return row

    def _archive(self,state):
        if row:=self._report(state,native=True):_write(self.previous,row)

    def report(self):
        old=_read(self.previous)
        if old and isinstance(old.get('classification'),str) and old['classification'] in STATUSES:
            r={'schema':1,'classification':old['classification'],'environment':_env(old.get('environment')),'events':_events(old.get('events'))}
            v=old.get('exception_code')
            if r['classification']=='native_crash' and isinstance(v,str) and CODE.fullmatch(v):r['exception_code']=v
            return r
        return self._report(self.state)

    def export(self):
        data=self.report()
        if data is None:return None
        text='Weapon Collector diagnostics (local export)\n'+json.dumps(data,ensure_ascii=True,indent=2)+'\n'
        _atomic(self.export_file,text.encode('ascii'))
        return self.export_file

    def delete(self):
        for p in (self.previous,self.export_file):p.unlink(missing_ok=True)
        if self.state is not None:
            self.state['events']=[]; self.state['pending']=[]; self._active.clear(); self._save()
        else:
            self.file.unlink(missing_ok=True)
