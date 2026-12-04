"""One cancellable worker at a time; cancellation and publication are serialized."""
import threading

from .domain import website_url
from .storage import now


class AnalysisJobs:
    def analyze_fixture(self,company_id):
        if not self.store.company(company_id)['is_demo']:
            raise ValueError('Для собственной компании укажите разрешённый URL')
        return self._start_analysis(company_id,self.base_url+'/fixture-site/',True)

    def analyze_external(self,company_id,payload):
        from .outbound import target_url
        company=self.store.company(company_id)
        if company['is_demo']:
            raise ValueError('Для внешнего сайта создайте собственную карточку; DEMO использует локальный образец')
        if payload.get('scope')!='external_url' or payload.get('confirm_authorized') is not True:
            raise ValueError('Подтвердите проверку собственного или разрешённого сайта')
        url=website_url(payload.get('url',company.get('website','')))
        if not url:raise ValueError('Укажите адрес сайта')
        url,_,_=target_url(url)
        return self._start_analysis(company_id,url,False)

    def _start_analysis(self,company_id,url,fixture):
        if not self.analysis_lock.acquire(blocking=False):
            raise ValueError('Анализ уже выполняется. Дождитесь завершения или остановки текущего задания')
        job_id=None
        try:
            with self.analysis_state_lock:
                if self.closing:raise ValueError('Приложение завершает работу')
                job_id=self.store.add_job('fixture-analysis' if fixture else 'site-analysis',
                                         'Браузерный анализ · локальный образец' if fixture else 'Технический анализ · собственный URL')
                event=threading.Event()
                self.active_analyses[job_id]=event
                self.store.finish_job(job_id,'queued',{'company_id':company_id,'cost':0,'external_network_requested':False,
                                                     'events':['Задание принято; ожидается запуск отдельного процесса']})
                self.executor.submit(self._execute_analysis,company_id,job_id,url,fixture,event)
        except Exception:
            with self.analysis_state_lock:
                self.active_analyses.pop(job_id,None)
                if job_id is not None:self.store.finish_job(job_id,'failed',{'error':'Не удалось запустить задание','cost':0})
            self.analysis_lock.release()
            raise
        return {'job_id':job_id}

    def cancel_analysis(self,job_id):
        with self.analysis_state_lock:
            job=self.store.job(job_id)
            if job['kind'] not in ('site-analysis','fixture-analysis'):
                raise ValueError('Остановка доступна только для анализа сайта')
            event=self.active_analyses.get(job_id)
            if event is None:
                if job['status']=='cancelled':return {'job_id':job_id,'status':'cancelled'}
                raise ValueError('Задание уже завершено или не выполняется в этом экземпляре')
            event.set()
            if job['status']!='stopping':
                details=job['details']
                details['events']=[*details.get('events',[]),'Пользователь запросил остановку; ожидается завершение дерева процессов']
                self.store.finish_job(job_id,'stopping',details)
            return {'job_id':job_id,'status':'stopping'}

    def _execute_analysis(self,company_id,job_id,url,fixture,event):
        from .site_process import run_site_process,run_fixture_process,AnalysisFailure,AnalysisCancelled
        measured={'scope':'local_fixture' if fixture else 'external_url','state':'failed',
                  'label':'Измерения локального тестового образца, не сайта этой компании' if fixture else 'Техническая проверка URL; принадлежность компании не подтверждалась',
                  'analyzed_url':url,'website_score':None,'lead_score':None,'problems':[],
                  'screenshots':{},'measured_at':now(),'external_network_requested':not fixture,'cost':0}
        try:
            with self.analysis_state_lock:
                if not event.is_set():
                    self.store.finish_job(job_id,'running',{**measured,'company_id':company_id,
                                          'events':['Запуск отдельного процесса с ограничением времени/памяти']})
            try:
                if event.is_set():raise AnalysisCancelled('Анализ остановлен пользователем')
                measured=(run_fixture_process if fixture else run_site_process)(url,self.store.path.parent/'analysis',cancel_event=event)
            except Exception as exc:
                measured.update(state='cancelled' if isinstance(exc,AnalysisCancelled) else 'failed',
                                error=str(exc) if isinstance(exc,AnalysisFailure) else 'Не удалось завершить анализ; проверьте Playwright/Chromium и доступную память',
                                website_score=None,lead_score=None,screenshots={})
            # If cancellation won this lock, a late result is never published.
            with self.analysis_state_lock:
                if event.is_set():
                    measured={**measured,'state':'cancelled','website_score':None,'lead_score':None,'screenshots':{},
                              'external_network_requested':False if fixture else None,
                              'network_activity_unknown':not fixture,
                              'error':'Анализ остановлен пользователем; незавершённый результат не применяется'}
                self.store.save_analysis(company_id,measured,job_id)
                events=(['Остановка завершена; процесс анализа и его дочерние процессы закрыты',
                         'Прежние измерения сохранены; возможные незавершённые PNG доступны в очистке неиспользуемых снимков']
                        if measured['state']=='cancelled' else ['Попытка записана; предыдущий результат сохранён']
                        if measured['state']=='failed' else ['Измерения и снимки сохранены','Принадлежность сайта компании не изменена'])
                self.store.finish_job(job_id,measured['state'],{**measured,'company_id':company_id,'events':events})
                self.active_analyses.pop(job_id,None)
        except Exception:
            # A storage/publication failure must not strand a runnable job.
            self.store.finish_job(job_id,'failed',{'company_id':company_id,'cost':0,
                                  'error':'Не удалось сохранить результат задания; предыдущие данные не удалены'})
        finally:
            with self.analysis_state_lock:self.active_analyses.pop(job_id,None)
            self.analysis_lock.release()
