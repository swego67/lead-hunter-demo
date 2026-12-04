import { Component, StrictMode } from 'react';
import type { ErrorInfo, ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './App';
import { normalizeInitialRoute } from './navigation';
import './react.css';

class Boundary extends Component<{children:ReactNode},{failed:boolean}> {
  state={failed:false};
  static getDerivedStateFromError(){return {failed:true};}
  componentDidCatch(_error:Error,_info:ErrorInfo){/* Keep user content out of logs. */}
  render(){return this.state.failed?<main><h1>Не удалось открыть интерфейс</h1><p>Данные остаются в рабочей базе. Обновите страницу. Если ошибка повторится, сохраните отчёт для поддержки.</p><button className="button primary" onClick={()=>location.reload()}>Повторить загрузку</button></main>:this.props.children;}
}
normalizeInitialRoute();
createRoot(document.getElementById('root')!).render(<StrictMode><Boundary><App/></Boundary></StrictMode>);
