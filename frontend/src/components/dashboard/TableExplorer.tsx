import { useEffect, useRef, useState } from 'react';
import { useSelector, useDispatch } from 'react-redux';
import { ArrowDown, ArrowUp, ArrowUpDown, ArrowUpRight, Boxes, ChevronLeft, ChevronRight, Download, FileSpreadsheet, KeyRound, Link2, Minus, Plus, RefreshCw, Search, Table2 } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import type { RootState, AppDispatch } from '@/store/store';
import { selectTable, sendPrompt } from '@/store/chatSlice';

interface TableInfo {
  name: string;
  kind: 'table' | 'view';
  columns: { name: string; type: string; primary: boolean }[];
  links: { from: string; table: string; to: string }[];
}
interface PageData {
  columns: string[];
  rows: (string | null)[][];
  more: boolean;
  limit: number;
}

function SchemaMap({ tables, choose }: { tables: TableInfo[]; choose: (name: string) => void }) {
  const viewport = useRef<HTMLDivElement>(null);
  const drag = useRef<{x: number; y: number} | null>(null);
  const [width, setWidth] = useState(0);
  const [zoom, setZoom] = useState(100);
  const [search, setSearch] = useState('');
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(viewport.current!);
    return () => observer.disconnect();
  }, []);
  const needle = search.trim().toLowerCase();
  const visible = tables.filter(t => [t.name, ...t.columns.map(c => c.name)].some(n => n.toLowerCase().includes(needle)));
  const scale = zoom / 100;
  const across = Math.min(Math.max(1, visible.length), Math.max(1, Math.floor(width / scale / 302)));
  const heights = Array<number>(across).fill(28);
  const cellWidth = Math.min(375, Math.max(302, width / scale / across));
  const positions = new Map(visible.map(t => {
    const slot = heights.indexOf(Math.min(...heights));
    const pos = { x: 20 + slot * cellWidth, y: heights[slot] };
    heights[slot] += 48 + 31 * t.columns.length + 38;
    return [t.name, pos];
  }));
  const w = across * cellWidth;
  const h = Math.max(...heights);
  return <>
    <div className="explore-tools">
      <label><Search size={15}/><input type="search" aria-label="Find tables or columns" placeholder="Find tables or columns" value={search} onChange={e => setSearch(e.target.value)}/></label>
      <div className="map-zoom">
        <button aria-label="Zoom out" disabled={zoom <= 50} onClick={() => setZoom(zoom - 10)}><Minus size={15}/></button>
        <button title="Reset map" onClick={() => { setZoom(100); viewport.current?.scrollTo(0,0); }}>{zoom}%</button>
        <button aria-label="Zoom in" disabled={zoom >= 160} onClick={() => setZoom(zoom + 10)}><Plus size={15}/></button>
      </div>
    </div>
    <div ref={viewport} className="schema-map" tabIndex={0} role="region" aria-label="Table map"
      onPointerDown={e => {
        if (e.pointerType !== 'mouse' || e.button !== 0 || (e.target as Element).closest('article')) return;
        const view = e.currentTarget;
        drag.current = { x: e.clientX + view.scrollLeft, y: e.clientY + view.scrollTop };
        view.setPointerCapture(e.pointerId);
      }}
      onPointerMove={e => {
        if (drag.current) e.currentTarget.scrollTo(drag.current.x - e.clientX, drag.current.y - e.clientY);
      }} onLostPointerCapture={() => { drag.current = null; }}>
      {!visible.length && <p className="p-6">No matching tables or columns.</p>}
      <div style={{ width: w * scale, height: h * scale, overflow: 'hidden' }}>
        <div style={{ width: w, height: h, position: 'relative', transform: 'scale(' + scale + ')', transformOrigin: '0 0' }}>
          <svg width={w} height={h} aria-hidden="true" className="map-links">
            {visible.flatMap(t => t.links.map((link, i) => {
              const a = positions.get(t.name)!;
              const b = positions.get(link.table);
              if (!b) return null;
              const x1 = a.x + (a.x <= b.x ? cellWidth - 40 : 0);
              const x2 = b.x + (a.x >= b.x ? cellWidth - 40 : 0);
              const join = x1 + (a.x <= b.x ? 15 : -15);
              const y = a.y + 64 + 31 * t.columns.findIndex(c => c.name === link.from);
              return <path key={t.name + i} d={['M',x1,y,'H',join,'V',b.y+22,'H',x2].join(' ')} />;
            }))}
          </svg>
          {visible.map(t => {
            const p = positions.get(t.name)!;
            return <article key={t.name} style={{ left: p.x, top: p.y, width: cellWidth - 40 }}>
              <button onClick={() => choose(t.name)} aria-label={'Open ' + t.name} title={t.name}>
                <Table2 size={16}/><strong>{t.name}</strong><small>{t.kind === 'view' ? 'View' : t.columns.length + ' fields'}</small><ArrowUpRight size={16}/>
              </button>
              {t.columns.map(c => {
                const link = t.links.find(l => l.from === c.name);
                return <div key={c.name} className="schema-field">
                  {c.primary ? <KeyRound size={13} aria-label="Primary key"/> : <span/>}
                  <span title={c.name}>{c.name}</span>
                  {link && <button title={'References ' + link.table + '.' + link.to} aria-label={'Go to ' + link.table + '.' + link.to} onClick={() => choose(link.table)}><Link2 size={14}/></button>}
                  <code title={c.type}>{c.type.replace('timestamp without time zone','timestamp').replace('character varying','varchar')}</code>
                </div>;
              })}
            </article>;
          })}
        </div>
      </div>
    </div>
    <footer><span>{visible.length} of {tables.length} sources</span><span>Open a table to see rows</span></footer>
  </>;
}

function download(name: string, data: PageData) {
  const csv = [data.columns, ...data.rows].map(row => row.map(cell => {
    const text = cell ?? '';
    const safe = /^[\s]*[=+@-]/.test(text) && !/^-?\d+(\.\d+)?$/.test(text) ? "'" + text : text;
    return '"' + safe.replaceAll('"', '""') + '"';
  }).join(',')).join('\r\n');
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name + '-preview.csv';
  a.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Rows({ table }: { table: string }) {
  const [search, setSearch] = useState('');
  const [query, setQuery] = useState({ search: '', offset: 0, sort: undefined as string | undefined, descending: false });
  const [page, setPage] = useState<PageData>();
  const [failed, setFailed] = useState(false);
  const update = (changes: Partial<typeof query>) => {
    setPage(undefined);
    setFailed(false);
    setQuery(q => ({ ...q, offset: 0, ...changes }));
  };
  useEffect(() => {
    let active = true;
    apiFetch<{data: PageData}>('/tables/preview', { method: 'POST', body: { table, ...query } }).then(res => {
      if (!active) return;
      if (res.ok && res.data.data) setPage(res.data.data);
      else setFailed(true);
    }).catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, [table, query]);
  const clipped = page?.rows.some(row => row.some(x => x && x.length > 512));
  return <>
    <form className="explore-tools" onSubmit={e => { e.preventDefault(); update({search}); }}>
      <label><input type="search" placeholder="Search rows" aria-label="Search rows" maxLength={120} value={search}
        onChange={e => { setSearch(e.target.value); if (!e.target.value && query.search) update({search:''}); }} />
      <button aria-label="Run search"><Search size={16}/></button></label>
      <button type="button" disabled={!page?.rows.length || clipped} title="Download this page as CSV" onClick={() => page && download(table, page)}><Download size={15}/>Page CSV</button>
    </form>
    {!page ? <div className="explorer-state" role="status">{failed ? <><p>Could not load rows.</p><button onClick={() => update({})}>Retry</button></> : 'Loading rows…'}</div> : <>
      <div className="row-grid" tabIndex={0} role="region" aria-label={table + ' rows'}>
        <table><thead><tr>{page.columns.map(c => <th key={c} aria-sort={query.sort === c ? (query.descending ? 'descending' : 'ascending') : 'none'}>
          <button onClick={() => update({sort: c, descending: query.sort === c && !query.descending})}>{c}
            {query.sort !== c ? <ArrowUpDown aria-hidden size={14}/> : query.descending ? <ArrowDown aria-hidden size={14}/> : <ArrowUp aria-hidden size={14}/>}
          </button>
        </th>)}</tr></thead>
        <tbody>{page.rows.map((row,i) => <tr key={i}>{row.map((cell,j) => <td key={j} title={cell ?? undefined}>
          {cell === null ? <i>NULL</i> : cell.length > 512 ? cell.slice(0,512) + '…' : cell}
        </td>)}</tr>)}</tbody></table>
        {!page.rows.length && <p role="status" className="p-5">{query.search ? 'No matching rows.' : 'No rows here yet.'}</p>}
      </div>
      {clipped && <p className="p-2 text-xs">Long values are shortened. CSV is unavailable for this preview.</p>}
      <footer>
        <span>{page.rows.length ? 'Rows ' + (query.offset + 1) + '–' + (query.offset + page.rows.length) : '0 rows'}</span>
        <div>
          <button disabled={!query.offset} onClick={() => update({offset: Math.max(0,query.offset - page.limit)})}><ChevronLeft size={15}/>Previous</button>
          <button disabled={!page.more} onClick={() => update({offset: query.offset + page.limit})}>Next<ChevronRight size={15}/></button>
        </div>
      </footer>
    </>}
  </>;
}

export default function TableExplorer({ upload, showChat }: { upload: () => void; showChat: () => void }) {
  const [tables, setTables] = useState<TableInfo[]>();
  const [failed, setFailed] = useState(false);
  const [revision, setRevision] = useState(0);
  const dispatch = useDispatch<AppDispatch>();
  const { table, isLoading, historyRequest } = useSelector((s: RootState) => s.chat);
  const refresh = () => { setFailed(false); setTables(undefined); setRevision(r => r + 1); };
  useEffect(() => {
    window.addEventListener('qurate:data-changed', refresh);
    return () => window.removeEventListener('qurate:data-changed', refresh);
  }, []);
  useEffect(() => {
    let active = true;
    apiFetch<{data: TableInfo[]}>('/tables').then(res => {
      if (!active) return;
      if (res.ok && Array.isArray(res.data.data)) setTables(res.data.data);
      else setFailed(true);
    }).catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, [revision]);
  useEffect(() => {
    if (table && tables && !tables.some(t => t.name === table)) dispatch(selectTable(undefined));
  }, [dispatch, table, tables]);
  return <section className="table-explorer" aria-label="Explore tables">
    <div className="map-nav">
      <button aria-pressed={!table} onClick={() => dispatch(selectTable(undefined))}><Boxes size={16}/>Map</button>
      <select aria-label="Open table" value={table || ''} onChange={e => dispatch(selectTable(e.target.value || undefined))}>
        <option value="">All tables</option>
        {tables?.map(t => <option key={t.name}>{t.name}</option>)}
      </select>
      <button onClick={refresh} title="Refresh tables" aria-label="Refresh tables"><RefreshCw size={15}/></button>
    </div>
    {failed ? <div className="explorer-state" role="alert">Could not load tables.<button onClick={refresh}>Try again</button></div> :
      !tables ? <div className="explorer-state" role="status">Loading tables…</div> :
      !tables.length ? <div className="explorer-state">
        <Table2 size={28}/><h2>No tables to show</h2><p>Import your data or create a task tracker. In a shared workspace, ask the owner for access.</p>
        <button onClick={upload}><FileSpreadsheet size={16}/>Import spreadsheet</button>
        <button disabled={isLoading || !!historyRequest} onClick={() => { showChat(); dispatch(sendPrompt('Create a tasks table')); }}><Plus size={16}/>Create task tracker</button>
      </div> : table ? <Rows key={table} table={table}/> : <SchemaMap tables={tables} choose={name => dispatch(selectTable(name))}/>}
  </section>;
}
