"""Bound the worker lifetime and kill its process tree, including Chromium."""
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path


class AnalysisFailure(ValueError):
    pass


class AnalysisCancelled(AnalysisFailure):
    pass


class WindowsJob:
    def __init__(self,process):
        import ctypes as c
        from ctypes import wintypes as w
        class Basic(c.Structure):
            _fields_=[("ProcessTime",c.c_longlong),("JobTime",c.c_longlong),("Flags",w.DWORD),
                      ("MinSet",c.c_size_t),("MaxSet",c.c_size_t),("Active",w.DWORD),
                      ("Affinity",c.c_size_t),("Priority",w.DWORD),("Scheduling",w.DWORD)]
        class IO(c.Structure):
            _fields_=[(name,c.c_ulonglong) for name in ("ReadOps","WriteOps","OtherOps","ReadBytes","WriteBytes","OtherBytes")]
        class Extended(c.Structure):
            _fields_=[("Basic",Basic),("IO",IO),("ProcessMemory",c.c_size_t),("JobMemory",c.c_size_t),
                      ("PeakProcess",c.c_size_t),("PeakJob",c.c_size_t)]
        kernel = c.WinDLL("kernel32",use_last_error=True)
        kernel.CreateJobObjectW.argtypes=[c.c_void_p,w.LPCWSTR]; kernel.CreateJobObjectW.restype=w.HANDLE
        kernel.SetInformationJobObject.argtypes=[w.HANDLE,c.c_int,c.c_void_p,w.DWORD]; kernel.SetInformationJobObject.restype=w.BOOL
        kernel.AssignProcessToJobObject.argtypes=[w.HANDLE,w.HANDLE]; kernel.AssignProcessToJobObject.restype=w.BOOL
        kernel.CloseHandle.argtypes=[w.HANDLE]; kernel.CloseHandle.restype=w.BOOL
        self.kernel,self.handle = kernel,kernel.CreateJobObjectW(None,None)
        limits = Extended(); limits.Basic.Flags=0x2000|0x200  # KILL_ON_CLOSE | JOB_MEMORY
        limits.JobMemory=1_073_741_824  # Entire worker/browser tree, 1 GiB on Windows.
        if not self.handle or not kernel.SetInformationJobObject(self.handle,9,c.byref(limits),c.sizeof(limits)) or not kernel.AssignProcessToJobObject(self.handle,int(process._handle)):
            self.close()
            raise AnalysisFailure("Не удалось ограничить процесс анализа; запуск остановлен")

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle=None


def worker_environment():
    # In particular, do not inherit GOOGLE_PLACES_API_KEY or other service keys.
    allowed=("SYSTEMROOT","WINDIR","TEMP","TMP","LOCALAPPDATA","USERPROFILE")
    env={name:os.environ[name] for name in allowed if name in os.environ}
    env.update(PYTHONIOENCODING="utf-8",PYTHONUTF8="1",PATH=os.defpath)
    local_browser = Path(__file__).resolve().parents[1] / '.browsers'
    if local_browser.is_dir():
        env['PLAYWRIGHT_BROWSERS_PATH'] = str(local_browser)
    return env


def run_site_process(url,directory,*,timeout=110,cancel_event=None):
    return run_worker(url,directory,timeout=timeout,cancel_event=cancel_event)


def run_fixture_process(url,directory,*,timeout=110,cancel_event=None):
    return run_worker(url,directory,timeout=timeout,cancel_event=cancel_event,fixture=True)


def run_worker(url,directory,*,timeout=110,cancel_event=None,fixture=False):
    if cancel_event is not None and cancel_event.is_set():
        raise AnalysisCancelled('Анализ остановлен пользователем')
    root=Path(__file__).resolve().parent.parent
    command=([sys.executable,'--site-worker'] if getattr(sys,'frozen',False) else [sys.executable,"-m","platform_app.site_worker"])
    process=subprocess.Popen(command,cwd=root,env=worker_environment(),
                             stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                             creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0,
                             start_new_session=os.name!="nt")
    job=None
    try:
        if os.name=="nt": job=WindowsJob(process)
        deadline=time.monotonic()+timeout
        data=json.dumps({"url":url,"directory":str(Path(directory).resolve()),"fixture":fixture}).encode()
        while True:
            if cancel_event is not None and cancel_event.is_set():
                raise AnalysisCancelled('Анализ остановлен пользователем')
            remaining=deadline-time.monotonic()
            if remaining<=0:
                raise subprocess.TimeoutExpired(process.args,timeout)
            try:
                stdout,_=process.communicate(data,timeout=min(.1,remaining))
                break
            except subprocess.TimeoutExpired:
                data=None  # communicate retains buffered input/output across retries.
        if process.returncode or len(stdout)>100_000:
            raise AnalysisFailure("Браузерная проверка не завершена. Проверьте Playwright/Chromium и доступную память (лимит процесса анализа — 1 ГиБ на Windows)")
        try:
            result=json.loads(stdout)
            if not isinstance(result,dict) or result.get("scope")!=("local_fixture" if fixture else "external_url") or result.get("state") not in ("completed","partial","failed"):
                raise ValueError()
            return result
        except (ValueError,UnicodeError):
            raise AnalysisFailure("Анализатор вернул некорректный результат") from None
    except subprocess.TimeoutExpired:
        raise AnalysisFailure("Превышено время проверки сайта (110 секунд); процесс браузера остановлен") from None
    finally:
        if job:
            job.close()
        elif os.name!="nt":
            try: os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError: pass
        if process.poll() is None: process.kill()
        process.communicate()
