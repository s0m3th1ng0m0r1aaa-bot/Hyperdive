"""Process-bound Windows counters and event correlation for Hypervision."""
from collections import deque
from datetime import datetime, timezone
import re
import time
from xml.etree import ElementTree as ET

import psutil
import pywintypes
import win32api
import win32event
import win32evtlog as log
import win32pdh as pdh
import win32process


class Game:
    def __init__(self, pid):
        self.process = psutil.Process(pid)
        self.pid = pid
        self.name = self.process.name()
        self.started = time.time()
        self.samples = deque(maxlen=90)
        self.handle = win32api.OpenProcess(0x100000 | 0x1000, False, pid)
        self.query = pdh.OpenQuery()
        self.counters = {}
        paths = {
            'GPU': r'\GPU Engine(*)\Utilization Percentage',
            'dedicada': r'\GPU Process Memory(*)\Dedicated Usage',
            'compartilhada': r'\GPU Process Memory(*)\Shared Usage',
            'dedicada total': r'\GPU Adapter Memory(*)\Dedicated Usage',
            'compartilhada total': r'\GPU Adapter Memory(*)\Shared Usage',
        }
        for key, path in paths.items():
            try:
                self.counters[key] = pdh.AddEnglishCounter(self.query, path)
            except pywintypes.error:
                continue
        self.collect()

    def collect(self):
        try:
            pdh.CollectQueryData(self.query)
            return True
        except pywintypes.error:
            return False

    def close(self):
        self.handle.Close()
        if self.query is not None:
            pdh.CloseQuery(self.query)

    def exit_code(self):
        if win32event.WaitForSingleObject(self.handle, 0) == win32event.WAIT_TIMEOUT:
            return None
        return win32process.GetExitCodeProcess(self.handle) & 0xffffffff

    def sample(self):
        values = {}
        if self.counters and self.collect():
            for key, counter in self.counters.items():
                try:
                    entries = pdh.GetFormattedCounterArray(counter, pdh.PDH_FMT_DOUBLE)
                except pywintypes.error:
                    continue
                if not entries:
                    continue
                if key == 'GPU':
                    engines = {}
                    for instance, percent in entries.items():
                        engine = instance.split('_', 2)[-1]
                        engines[engine] = engines.get(engine, 0) + percent
                    values['GPU total'] = round(min(100, max(engines.values())), 1)
                if key.endswith(' total'):
                    values[key] = round(sum(entries.values())/1048576, 1)
                else:
                    own = [v for name, v in entries.items() if name.startswith(f'pid_{self.pid}_')]
                    if own:
                        values[key] = round(max(own) if key == 'GPU' else sum(own)/1048576, 1)
        try:
            values['RAM'] = round(self.process.memory_info().rss/1048576)
            values['RAM livre'] = round(psutil.virtual_memory().available/1048576)
        except psutil.Error:
            pass
        self.samples.append((time.time(), values))

    def metrics(self):
        lines = []
        for key in ('GPU', 'dedicada', 'compartilhada', 'RAM', 'GPU total', 'dedicada total', 'compartilhada total', 'RAM livre'):
            if key in ('GPU', 'GPU total'):
                lines.append('Processo' if key == 'GPU' else 'Sistema')
            points = [(t, v[key]) for t, v in self.samples if key in v]
            if not points:
                lines.append(key + ' indisponível')
                continue
            when, last = points[-1]
            peak = (min if key == 'RAM livre' else max)(v for _, v in points)
            unit = '%' if key.startswith('GPU') else ' MiB'
            label = 'GPU (motor mais ocupado)' if key.startswith('GPU') else key
            extreme = 'mín.' if key == 'RAM livre' else 'pico'
            lines.append(f'{label} {last:g}{unit} · {extreme} {peak:g}{unit} · {clock(when)}')
        return '\n'.join(lines)


def clock(t):
    return time.strftime('%H:%M:%S', time.localtime(t))


def parse_event(xml, name, pid, since, until):
    root = ET.fromstring(xml)
    system = root.find('{*}System')
    provider = system.find('{*}Provider').get('Name')
    code = system.findtext('{*}EventID')
    when = system.find('{*}TimeCreated').get('SystemTime')
    t = datetime.fromisoformat(when.replace('Z', '+00:00')).timestamp()
    if not since <= t <= until:
        return None
    fields = {d.get('Name'): d.text or '' for d in root.findall('.//{*}Data')}
    if provider == 'Display' and code == '4101':
        return 'driver', clock(t) + ' · Display 4101 · recuperação do driver de vídeo no sistema'
    if provider == 'Windows Error Reporting' and code == '1001':
        if fields.get('EventName') == 'LiveKernelEvent' and fields.get('P1') in ('117','141'):
            return 'driver', clock(t) + ' · LiveKernelEvent ' + fields['P1'] + ' no sistema'
        if fields.get('P1','').casefold() == name.casefold() and fields.get('EventName') in ('APPCRASH','BEX','BEX64','AppHangB1'):
            return 'related', clock(t) + ' · WER 1001 · ' + fields['EventName'] + ' com mesmo executável'
        return None
    if (provider, code) not in (('Application Error','1000'), ('Application Hang','1002')):
        return None
    if fields.get('AppName','').casefold() != name.casefold():
        return None
    raw = fields.get('ProcessId','')
    if not raw or int(raw, 0) != pid:
        return None
    if code == '1002':
        return 'hang', clock(t) + ' · Application Hang 1002 · aplicativo travou'
    details = [v for v in (fields.get('ModuleName'), fields.get('ExceptionCode'))
               if v and re.fullmatch(r'[\w.+-]{1,100}', v)]
    return 'fault', ' · '.join([clock(t), 'Application Error 1000', *details])


def events(game, ended):
    since = max(game.started, ended-60)
    stamp = datetime.fromtimestamp(since, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')
    found = []
    for channel, ids in [('Application','EventID=1000 or EventID=1001 or EventID=1002'),
                         ('System','EventID=4101')]:
        query = f"*[System[({ids}) and TimeCreated[@SystemTime >= '{stamp}']]]"
        try:
            result = log.EvtQuery(channel, log.EvtQueryChannelPath | log.EvtQueryReverseDirection, query)
            for event in log.EvtNext(result, 128, 1000):
                try:
                    item = parse_event(log.EvtRender(event, log.EvtRenderEventXml),
                                       game.name, game.pid, since, ended+8)
                    if item and item not in found:
                        found.append(item)
                except (AttributeError, ValueError, ET.ParseError):
                    continue
        except pywintypes.error:
            found.append(('unavailable', 'Log indisponível · '+channel))
    return found


def diagnosis(code, records, errors):
    kinds = {kind for kind, _ in records}
    if 'fault' in kinds:
        status = 'O Windows registrou uma falha no processo.'
    elif code:
        status = f'O processo terminou com código 0x{code:08X}. A causa está em aberto.'
    else:
        status = 'O programa fechou com código zero. O registro consultado não confirma crash.'
    if 'driver' in kinds or any('DEVICE_' in e for e in errors):
        tip = 'Há indícios gráficos. Teste com as sobreposições desativadas e confira a versão do driver.'
    elif code == 0xC0000005:
        tip = 'Houve uma violação de acesso. Confira o módulo com falha e teste o jogo sem mods.'
    elif 'hang' in kinds:
        tip = 'O Windows também registrou travamento. Compare o horário com o log do jogo.'
    elif code or kinds.intersection({'fault','related'}):
        tip = 'Confira o log do jogo no mesmo horário e verifique a integridade dos arquivos.'
    else:
        tip = 'Se a saída foi inesperada, confira o último registro do jogo.'
    return status, tip
