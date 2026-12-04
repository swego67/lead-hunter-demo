import type {RefObject} from 'react';
import type {Company} from './types';
import {MessageLibrary} from './MessageLibrary';

interface Props {
  companies: Company[];
  guard: RefObject<()=>boolean>;
  libraryVisible: boolean;
  onSaved: () => void;
}

export function MessagesPage({companies,guard,libraryVisible,onSaved}:Props){
  return <section className="messages-workspace" aria-labelledby="messages-title">
    <div className="page-heading"><h1 id="messages-title">Сообщения</h1></div>
    {libraryVisible?<MessageLibrary companies={companies.filter(company=>company.lifecycle==='active')} guard={guard} onSaved={onSaved}/>:null}
  </section>;
}
