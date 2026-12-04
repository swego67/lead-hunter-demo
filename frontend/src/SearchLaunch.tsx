export function SearchLaunch({visible}:{visible:boolean}){
 return <a className="button secondary" href="#page=research" aria-hidden={!visible||undefined}>Начать поиск компаний</a>;
}
