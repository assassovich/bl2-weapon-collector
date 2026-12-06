"""Texts for the catalog safety controls, keyed by the effective game locale."""
from .i18n import language

_KEYS = (
    'safe.button', 'safe.tip', 'safe.kept', 'auto.button', 'auto.tip', 'on', 'off',
    'restore.button', 'restore.tip', 'restore.menu_only', 'restore.none', 'restore.choose',
    'restore.entry', 'restore.auto', 'restore.reset', 'restore.previous',
    'restore.ask', 'restore.warning', 'restore.done', 'restore.error',
)
_TEXT = {
    'en': (
        'Safe F8 salvage', 'Keep marked items that add no new parts, including duplicates in the same batch.',
        'Items kept with no new parts: {count}.', 'Automatic catalog backups',
        'Keep the five latest automatic copies after new unlocks. Reset and restore copies are not rotated.',
        'On', 'Off', 'Restore Part Collection', 'Choose and restore a valid backup. Main menu only.',
        'Restore is available only in the main menu. Leave the game session first.',
        'No valid catalog backups were found.', 'Choose a backup to restore.',
        '{kind} · {date} · Parts: {count}', 'Automatic', 'Before reset', 'Before restore',
        'Restore this backup?', 'Replace the collection with the {count} unlocks in this backup? The current file is saved first. Your items will not change.',
        'Parts in the restored collection: {count}. Your items did not change.',
        'Restore failed. See the SDK log for details.',
    ),
    'ru': (
        'Безопасный разбор по F8', 'Не разбирать помеченные предметы без новых деталей, включая дубликаты в одной партии.',
        'Оставлено предметов без новых деталей: {count}.', 'Автоматические копии каталога',
        'Хранить пять последних автокопий после открытия деталей. Копии перед сбросом и восстановлением не удаляются.',
        'Вкл.', 'Выкл.', 'Восстановить коллекцию деталей', 'Выбрать подходящую резервную копию. Только в главном меню.',
        'Восстановление доступно только из главного меню. Сначала выйди из игровой сессии.',
        'Нет подходящих резервных копий каталога.', 'Выбери резервную копию для восстановления.',
        '{kind} · {date} · Деталей: {count}', 'Автокопия', 'Перед сбросом', 'Перед восстановлением',
        'Восстановить эту копию?', 'Заменить коллекцию копией (открыто деталей: {count})? Текущий файл сначала будет сохранён. Предметы не изменятся.',
        'Деталей в восстановленной коллекции: {count}. Предметы не изменились.',
        'Восстановление не удалось. Подробности в журнале SDK.',
    ),
    'fr': (
        'Démontage sécurisé (F8)', 'Conserve les objets marqués sans nouvelle pièce, y compris les doublons du même lot.',
        'Objets conservés faute de nouvelle pièce : {count}.', 'Sauvegardes automatiques du catalogue',
        'Conserve les cinq dernières copies automatiques après les déblocages. Les copies de réinitialisation et de restauration sont conservées.',
        'Oui', 'Non', 'Restaurer la collection de pièces', 'Choisir une sauvegarde valide à restaurer. Menu principal uniquement.',
        'Restauration possible uniquement depuis le menu principal. Quittez la partie en cours.',
        'Aucune sauvegarde valide du catalogue.', 'Choisissez une sauvegarde à restaurer.',
        '{kind} · {date} · Pièces : {count}', 'Automatique', 'Avant réinitialisation', 'Avant restauration',
        'Restaurer cette sauvegarde ?', 'Remplacer la collection par cette sauvegarde de {count} pièces débloquées ? Le fichier actuel sera d’abord sauvegardé. Vos objets ne changeront pas.',
        'Pièces dans la collection restaurée : {count}. Vos objets n’ont pas changé.',
        'Échec de la restauration. Consultez le journal du SDK.',
    ),
    'de': (
        'Sichere Zerlegung mit F8', 'Behält markierte Gegenstände ohne neue Teile, auch Duplikate im gleichen Durchgang.',
        'Gegenstände ohne neue Teile behalten: {count}.', 'Automatische Katalogsicherungen',
        'Behält nach Freischaltungen die fünf neuesten automatischen Kopien. Kopien vor dem Zurücksetzen und Wiederherstellen bleiben erhalten.',
        'An', 'Aus', 'Teilesammlung wiederherstellen', 'Eine gültige Sicherung wählen und wiederherstellen. Nur im Hauptmenü.',
        'Die Wiederherstellung ist nur im Hauptmenü möglich. Beende zuerst die Spielsitzung.',
        'Keine gültigen Katalogsicherungen gefunden.', 'Wähle eine Sicherung zur Wiederherstellung.',
        '{kind} · {date} · Teile: {count}', 'Automatisch', 'Vor dem Zurücksetzen', 'Vor Wiederherstellung',
        'Diese Sicherung wiederherstellen?', 'Die Sammlung durch diese Sicherung mit {count} freigeschalteten Teilen ersetzen? Die aktuelle Datei wird zuerst gesichert. Gegenstände bleiben unverändert.',
        'Teile in der wiederhergestellten Sammlung: {count}. Gegenstände unverändert.',
        'Wiederherstellung fehlgeschlagen. Siehe SDK-Protokoll.',
    ),
    'it': (
        'Smontaggio sicuro con F8', 'Conserva gli oggetti contrassegnati senza parti nuove, inclusi i duplicati nello stesso gruppo.',
        'Oggetti conservati senza parti nuove: {count}.', 'Backup automatici del catalogo',
        'Conserva le ultime cinque copie automatiche dopo gli sblocchi. I backup di azzeramento e ripristino restano intatti.',
        'Sì', 'No', 'Ripristina la collezione di parti', 'Scegli un backup valido da ripristinare. Solo nel menu principale.',
        'Il ripristino è disponibile solo dal menu principale. Esci prima dalla sessione.',
        'Nessun backup valido del catalogo.', 'Scegli un backup da ripristinare.',
        '{kind} · {date} · Parti: {count}', 'Automatico', 'Prima dell’azzeramento', 'Prima del ripristino',
        'Ripristinare questo backup?', 'Sostituire la collezione con le {count} parti sbloccate in questo backup? Prima verrà salvato il file attuale. I tuoi oggetti non cambieranno.',
        'Parti nella collezione ripristinata: {count}. I tuoi oggetti non sono cambiati.',
        'Ripristino non riuscito. Consulta il registro SDK.',
    ),
    'es': (
        'Desguace seguro con F8', 'Conserva los objetos marcados que no aportan piezas nuevas, incluidos los duplicados del mismo lote.',
        'Objetos conservados sin piezas nuevas: {count}.', 'Copias automáticas del catálogo',
        'Conserva las cinco últimas copias automáticas al desbloquear piezas. Las copias previas a reinicios y restauraciones no se eliminan.',
        'Sí', 'No', 'Restaurar colección de piezas', 'Elige una copia válida para restaurar. Solo en el menú principal.',
        'Solo se puede restaurar desde el menú principal. Sal primero de la partida.',
        'No se encontró ninguna copia válida del catálogo.', 'Elige una copia de seguridad para restaurar.',
        '{kind} · {date} · Piezas: {count}', 'Automática', 'Antes del reinicio', 'Antes de restaurar',
        '¿Restaurar esta copia?', '¿Sustituir la colección por las {count} piezas desbloqueadas de esta copia? Primero se guardará el archivo actual. Tus objetos no cambiarán.',
        'Piezas en la colección restaurada: {count}. Tus objetos no han cambiado.',
        'No se pudo restaurar. Consulta el registro del SDK.',
    ),
    'ja': (
        'F8 セーフ分解', '新しいパーツを追加できないマーク済みアイテムは残します。同じ一括処理内の重複も対象です。',
        '新しいパーツがなく保持したアイテム: {count} 個。', 'カタログの自動バックアップ',
        'パーツ解放後の自動バックアップを最新5件まで保持します。リセット前と復元前のコピーは削除されません。',
        'オン', 'オフ', 'パーツコレクションを復元', '有効なバックアップを選んで復元します。メインメニューでのみ使用できます。',
        '復元はメインメニューでのみ行えます。先にゲームセッションを終了してください。',
        '有効なカタログのバックアップが見つかりません。', '復元するバックアップを選択してください。',
        '{kind} · {date} · パーツ: {count}', '自動', 'リセット前', '復元前',
        'このバックアップを復元しますか？', 'パーツ {count} 個を解放済みのバックアップでコレクションを置き換えますか？ 現在のファイルは先に保存されます。アイテムは変更されません。',
        '復元されたコレクションのパーツ: {count} 個。アイテムは変更されていません。',
        '復元できませんでした。詳しくは SDK ログをご確認ください。',
    ),
    'ko': (
        'F8 안전 분해', '새 부품을 추가하지 않는 표시된 아이템은 남깁니다. 같은 일괄 처리의 중복도 포함됩니다.',
        '새 부품이 없어 남긴 아이템: {count}개.', '카탈로그 자동 백업',
        '새 부품을 해제하면 최근 자동 백업 5개를 보관합니다. 초기화 및 복원 전 백업은 삭제하지 않습니다.',
        '켜기', '끄기', '부품 컬렉션 복원', '유효한 백업을 선택해 복원합니다. 메인 메뉴에서만 가능합니다.',
        '복원은 메인 메뉴에서만 가능합니다. 먼저 게임 세션을 종료하세요.',
        '유효한 카탈로그 백업이 없습니다.', '복원할 백업을 선택하세요.',
        '{kind} · {date} · 부품: {count}개', '자동', '초기화 전', '복원 전',
        '이 백업을 복원할까요?', '컬렉션을 이 백업의 해제된 부품 {count}개로 바꿀까요? 현재 파일은 먼저 백업합니다. 아이템은 바뀌지 않습니다.',
        '복원된 컬렉션의 부품: {count}개. 아이템은 바뀌지 않았습니다.',
        '복원에 실패했습니다. SDK 로그를 확인하세요.',
    ),
    'zh-Hant': (
        'F8 安全拆解', '保留無法解鎖新零件的已標記物品，包括同一批次中的重複物品。',
        '沒有新零件而保留的物品：{count} 件。', '自動備份目錄',
        '解鎖零件後保留最近五份自動備份。重設及還原前的備份不會刪除。',
        '開啟', '關閉', '還原零件收藏', '選擇有效備份來還原。僅限主選單。',
        '只能從主選單還原。請先離開遊戲階段。',
        '找不到有效的目錄備份。', '請選擇要還原的備份。',
        '{kind} · {date} · 零件：{count}', '自動', '重設前', '還原前',
        '要還原這份備份嗎？', '要將收藏替換成這份包含 {count} 個已解鎖零件的備份嗎？會先儲存目前的檔案，物品不會變更。',
        '還原後的收藏有 {count} 個零件。物品沒有變更。',
        '還原失敗，請查看 SDK 記錄。',
    ),
}
_MESSAGES = {locale: dict(zip(_KEYS, texts, strict=True)) for locale, texts in _TEXT.items()}
for _locale, _message in {
    'en': 'Permanently dismantle {count} items marked as trash in your backpack? New parts: {parts}.',
    'ru': 'Разобрать безвозвратно предметы из своего рюкзака с меткой «Мусор»: {count}? Новых деталей: {parts}.',
    'fr': 'Démonter définitivement {count} objets marqués comme déchets dans votre sac ? Nouvelles pièces : {parts}.',
    'de': '{count} als Schrott markierte Gegenstände aus deinem Rucksack endgültig zerlegen? Neue Teile: {parts}.',
    'it': 'Smontare definitivamente {count} oggetti segnati come scarti nello zaino? Nuovi componenti: {parts}.',
    'es': '¿Desmontar definitivamente {count} objetos marcados como basura en tu mochila? Piezas nuevas: {parts}.',
    'ja': 'バックパックのジャンク指定アイテム{count}個を分解しますか？ 元に戻せません。新規パーツ：{parts}。',
    'ko': '가방에서 쓰레기로 표시한 아이템 {count}개를 영구 분해할까요? 새 부품: {parts}개.',
    'zh-Hant': '要永久拆解背包內標為垃圾的 {count} 件物品嗎？新零件：{parts}。',
}.items():
    _MESSAGES[_locale]['coop.confirm'] = _message


def safety_tr(key, /, **params):
    text = _MESSAGES.get(language(), _MESSAGES['en']).get(key)
    if text is None:
        text = _MESSAGES['en'][key]
    return text.format(**params) if params else text
