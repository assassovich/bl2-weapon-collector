"""Labels for local diagnostics; English fallback for other game locales."""
from .i18n import language

EN = {
    'title':'Weapon Collector diagnostics','option':'Crash diagnostics (local)',
    'tip':'Off by default. Keep a short local journal of risky workshop steps. Never uploads data.',
    'report':'View crash report','report_tip':'Preview, export or delete the local report. Nothing is sent.',
    'none':'There is no local report to show.',
    'python_error':'Python error in a recorded Weapon Collector operation.',
    'interrupted':'A recorded operation did not finish. A crash was not verified.',
    'native_crash':'A native game crash was matched to this session. The last mod operation is a clue, not proof of cause.',
    'save':'Save local report','delete':'Delete report','sure':'Delete the saved report and current recorded steps? This does not touch game crash dumps.',
    'saved':'Report saved locally in sdk_mods/settings/weapon_collector_diagnostics/WeaponCollector-report.txt. Review the file before attaching it to a bug report. Nothing was sent.',
    'saved_open':'Open saved report','deleted':'The local report was deleted.',
    'fail':'Could not access the local report. No data was sent.','manual':'GitHub Issues are public. Review your copy before attaching it.',
}
RU = {
    'title':'Диагностика Weapon Collector','option':'Диагностика сбоев (локально)',
    'tip':'По умолчанию выключена. Сохраняет короткий журнал действий мастерской. Ничего не отправляет.',
    'report':'Просмотреть отчёт о сбое','report_tip':'Просмотр, сохранение или удаление локального отчёта. Ничего не отправляется.',
    'none':'Нет локального отчёта для просмотра.',
    'python_error':'Ошибка Python во время записанной операции Weapon Collector.',
    'interrupted':'Записанная операция не завершилась. Вылет игры не подтверждён.',
    'native_crash':'Дамп подтверждает вылет игры в этом запуске. Последняя операция мода — подсказка, а не доказательство причины.',
    'save':'Сохранить локальный отчёт','delete':'Удалить отчёт','sure':'Удалить отчёт и записанные шаги текущего запуска? Дампы игры не будут затронуты.',
    'saved':'Отчёт сохранён в sdk_mods/settings/weapon_collector_diagnostics/WeaponCollector-report.txt. Проверьте файл перед отправкой. Ничего не отправлено.',
    'saved_open':'Открыть сохранённый отчёт','deleted':'Локальный отчёт удалён.',
    'fail':'Не удалось открыть, сохранить или удалить отчёт. Ничего не отправлено.','manual':'GitHub Issues публичны. Проверьте файл, прежде чем прикладывать его к заявке.',
}


def diagnostic_tr(key):
    return (RU if language()=='ru' else EN)[key]
