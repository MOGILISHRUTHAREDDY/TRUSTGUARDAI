import { ChevronRight, Fingerprint, Menu, Moon, Sun, X } from 'lucide-react'
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { navSections } from '../navigation'
import { useWorkspace } from '../workspace'
import { Brand } from './common'
import { Button } from './ui/primitives'

export function Shell({ children }: { children: ReactNode }) {
  const { pathname } = useLocation()
  const [menu, setMenu] = useState(false)
  const restoreFocus = useRef(false)
  const trigger = useRef<HTMLButtonElement>(null)
  const closeButton = useRef<HTMLButtonElement>(null)

  function closeMenu() {
    restoreFocus.current = true
    setMenu(false)
  }

  useLayoutEffect(() => {
    if (menu) closeButton.current?.focus()
    else if (restoreFocus.current) {
      restoreFocus.current = false
      trigger.current?.focus()
    }
  }, [menu])
  const { theme, setTheme } = useWorkspace()
  const title = navSections.flatMap(section => section.items).find(item => item.path === pathname)?.label
    ?? (pathname.startsWith('/results') ? 'Analysis results' : 'Workspace')

  useEffect(() => {
    if (!menu) return
    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') closeMenu()
    }
    const viewport = window.matchMedia?.('(max-width: 760px)')
    function onResize(event: MediaQueryListEvent) {
      if (!event.matches) setMenu(false)
    }
    window.addEventListener('keydown', onKey)
    viewport?.addEventListener('change', onResize)
    return () => {
      window.removeEventListener('keydown', onKey)
      viewport?.removeEventListener('change', onResize)
    }
  }, [menu])

  return <div className="app-shell">
    <a href="#main-content" className="skip-link">Skip to content</a>
    {menu && <button className="mobile-overlay" aria-hidden="true" tabIndex={-1} onClick={closeMenu} />}
    <aside id="workspace-sidebar" className={'sidebar' + (menu ? ' sidebar-open' : '')} role={menu ? 'dialog' : undefined} aria-modal={menu || undefined} aria-label={menu ? 'Workspace menu' : undefined}>
      <div className="sidebar-brand"><Link to="/welcome" aria-label="TruthLens AI home" onClick={() => setMenu(false)}><Brand /></Link><button type="button" className="icon-button mobile-only" ref={closeButton} onClick={closeMenu} aria-label="Close menu"><X size={20} /></button></div>
      <nav aria-label="Workspace navigation" className="nav">
        {navSections.map(section => <div className="nav-group" key={section.title}><p>{section.title}</p>{section.items.map(({ path, label, icon: Icon }) => <NavLink end to={path} key={path} onClick={() => setMenu(false)}><Icon size={17} aria-hidden="true" /><span>{label}</span></NavLink>)}</div>)}
      </nav>
      <div className="sidebar-footer"><Link to="/settings" onClick={() => setMenu(false)}><Fingerprint size={17} aria-hidden="true" /><span><b>Privacy controls</b><small>History is off by default</small></span><ChevronRight size={14} aria-hidden="true" /></Link></div>
    </aside>
    <div className="workspace" inert={menu}>
      <header className="topbar"><div className="breadcrumbs"><button className="icon-button mobile-only" type="button" aria-label="Open menu" ref={trigger} aria-controls="workspace-sidebar" aria-expanded={menu} onClick={() => setMenu(!menu)}><Menu size={21} /></button><span>Workspace</span><ChevronRight size={14} aria-hidden="true" /><b>{title}</b></div><div className="topbar-right"><Button className="icon-button" variant="ghost" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')} aria-label={'Switch to ' + (theme === 'dark' ? 'light' : 'dark') + ' theme'}>{theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}</Button></div></header>
      <main id="main-content" className="content" tabIndex={-1}>{children}</main>
      <footer className="workspace-footer"><span>TruthLens AI</span><Link to="/about">Methodology and limitations</Link></footer>
    </div>
  </div>
}
