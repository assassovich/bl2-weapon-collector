"""Pagination-free layout and selection for the native inspection panel."""
from dataclasses import dataclass
from math import ceil


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    w: float
    h: float

    def contains(self, x, y):
        return self.x <= x < self.x+self.w and self.y <= y < self.y+self.h


@dataclass(frozen=True)
class Layout:
    x: float
    y: float
    w: float
    h: float
    tabs: tuple
    rows: tuple
    footer_y: float
    install: Rect


    def contains(self, x, y):
        return self.x <= x < self.x+self.w and self.y <= y < self.y+self.h

    def hit(self, x, y):
        x,y=x-self.x,y-self.y
        for key,boxes in (("slot",self.tabs),("row",self.rows)):
            for i,rect in enumerate(boxes):
                if rect.contains(x,y):
                    return key,i
        if self.install.contains(x,y):
            return "install",0
        return None


def layout(stage_w, stage_h, aspect, count, slots=4):
    # The native movie fits vertically and clips the centered stage on narrow displays.
    right=(stage_w+min(stage_w,stage_h*aspect))/2
    margin=max(12,stage_w*.018)
    x=max(stage_w*.645,right-margin-stage_w*.315)
    y=stage_h*.055
    w=right-x-margin
    h=stage_h*.835
    first=91+33*((max(1,slots)-1)//4)
    footer=h-111
    inset=18
    usable=w-2*inset
    row_bottom=footer
    cols=max(1,ceil(count/max(1,int((row_bottom-first)//25))))
    column_rows=ceil(count/cols) if count else 0
    row_h=min(47,(row_bottom-first)/max(1,column_rows))
    col_w=(usable+3)/cols
    rects=tuple(Rect(inset+i//column_rows*col_w,first+i%column_rows*row_h,col_w-3,row_h-3)
                for i in range(count))
    cols_tab=min(4,slots) or 1
    tab_w=(usable+3)/cols_tab
    tabs=tuple(Rect(inset+(i%cols_tab)*tab_w,50+33*(i//cols_tab),tab_w-3,31) for i in range(slots))
    half=(usable-5)/2
    return Layout(x,y,w,h,tabs,rects,footer,Rect(inset,h-72,half,30))


@dataclass
class Choice:
    index: int | None = None

    def choose(self, rows, index):
        if not 0<=index<len(rows):
            return None
        self.index=index
        part,state=rows[index]
        return None if state=="installed" else part

    def move(self, rows, delta):
        if not rows:
            return None
        index=0 if self.index is None else max(0,min(len(rows)-1,self.index+delta))
        return self.choose(rows,index)

    def installable(self, rows):
        if self.index is None or not 0<=self.index<len(rows):
            return None
        part,state=rows[self.index]
        return part if state=="unlocked" else None
