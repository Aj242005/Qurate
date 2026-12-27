import { useRef, useState } from 'react';
import { Link } from 'react-router';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import { ArrowRight, ArrowLeft, BarChart3, Check, Database, Menu, ShieldCheck, Table2, X } from 'lucide-react';
import { FaFileCsv, FaFileExcel } from 'react-icons/fa6';
import { SiPostgresql } from 'react-icons/si';
import './landing.css';

const rows = [
  { region: 'North', revenue: '$62,400', growth: '+18.2%', width: '84%' },
  { region: 'West', revenue: '$48,900', growth: '+11.4%', width: '66%' },
  { region: 'South', revenue: '$41,700', growth: '+9.1%', width: '56%' },
];

const sceneSteps = [
  { title: 'Ask a question', detail: 'Try “Which region earned the most revenue last quarter?”' },
  { title: 'Check the query', detail: 'Qurate checks the SQL against your workspace permissions.' },
  { title: 'Compare results', detail: 'See revenue by region in a bar chart or a sortable table.' },
];

function Mark() {
  return <svg aria-hidden="true" className="q-mark" viewBox="0 0 32 32" fill="currentColor">
    <path d="M0 0h10v7l4 4h7v7l4 4h7v10H22v-7l-4-4h-7v-7l-4-4H0zM22 0h10v10H22zM0 22h10v10H0z" />
  </svg>;
}

function ProductPreview() {
  const [view, setView] = useState<'chart' | 'table'>('chart');
  const reduceMotion = Boolean(useReducedMotion());
  return <div className="q-preview" aria-label="Illustrative Qurate product preview">
    <div className="q-preview-head"><div className="q-preview-brand"><Mark /> qurate.</div><span className="q-preview-status"><span /> Demo workspace</span></div>
    <div className="q-preview-body">
      <div className="q-preview-side" aria-hidden="true">
        <span className="q-preview-side-line active"><BarChart3 size={15} /> Analysis</span>
        <span className="q-preview-side-line"><Database size={15} /> Sources</span>
        <span className="q-preview-side-line"><Table2 size={15} /> Tables</span>
        <div className="q-preview-side-foot">SALES_Q1<br /><strong>3 regions</strong></div>
      </div>
      <div className="q-preview-main">
        <div className="q-preview-question"><span className="q-preview-prompt">YOU ASKED</span><p>Compare Q1 revenue by region.</p></div>
        <div className="q-preview-result-head"><div><span className="q-preview-prompt">Q1 REVENUE</span><h3>North leads this quarter</h3></div><span className="q-preview-rowcount">3 rows</span></div>
        <div className="q-preview-tabs" role="group" aria-label="Preview result format">
          <button type="button" aria-pressed={view === 'chart'} onClick={() => setView('chart')}>Chart</button>
          <button type="button" aria-pressed={view === 'table'} onClick={() => setView('table')}>Table</button>
        </div>
        <AnimatePresence mode="wait" initial={false}><motion.div key={view} className="q-preview-flip" initial={reduceMotion ? false : { rotateY: -60, clipPath: 'inset(0 0 100% 0)', opacity: .5 }} animate={{ rotateY: 0, clipPath: 'inset(0 0 0% 0)', opacity: 1 }} exit={reduceMotion ? undefined : { rotateY: 60, opacity: .5 }} transition={{ duration: .3, ease: [.16, 1, .3, 1] }}>
          {view === 'chart' ? <div className="q-chart" role="img" aria-label="Example revenue: North 62,400 dollars, West 48,900 dollars, South 41,700 dollars">{rows.map(row => <div className="q-chart-row" key={row.region}><span>{row.region}</span><div className="q-chart-track"><span style={{ width: row.width }} /></div><strong>{row.revenue}</strong></div>)}</div>
            : <div className="q-table-wrap"><table className="q-result-table"><thead><tr><th>Region</th><th>Revenue</th><th>Growth</th></tr></thead><tbody>{rows.map(row => <tr key={row.region}><td>{row.region}</td><td>{row.revenue}</td><td>{row.growth}</td></tr>)}</tbody></table></div>}
        </motion.div></AnimatePresence>
        <div className="q-preview-footer"><Check size={14} /> SQL checked <span>Source: sales_q1</span></div>
      </div>
    </div>
  </div>;
}

export default function Landing() {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuToggle = useRef<HTMLButtonElement>(null);
  const [sceneStep, setSceneStep] = useState(0);
  const reduceMotion = Boolean(useReducedMotion());
  const nextStep = () => setSceneStep(current => (current + 1) % sceneSteps.length);
  const previousStep = () => setSceneStep(current => (current + sceneSteps.length - 1) % sceneSteps.length);

  return <div className="q-site">
    <main>
      <section className="q-hero" aria-labelledby="q-hero-title">
        <nav aria-label="Main navigation" className="q-site-nav" onKeyDown={event => {
          if (event.key === 'Escape' && menuOpen) {
            setMenuOpen(false);
            menuToggle.current?.focus();
          }
        }} onBlur={event => {
          if (!event.currentTarget.contains(event.relatedTarget)) setMenuOpen(false);
        }}>
          <Link to="/" className="q-nav-brand q-site-logo" aria-label="Qurate home">qurate.<Mark /></Link>
          <button ref={menuToggle} type="button" className="q-menu-toggle" aria-label={menuOpen ? 'Close menu' : 'Open menu'} aria-controls="main-links" aria-expanded={menuOpen} onClick={() => setMenuOpen(!menuOpen)}>{menuOpen ? <X /> : <Menu />}</button>
          <div id="main-links" className={menuOpen ? 'q-site-links open' : 'q-site-links'}>
            <a href="#product" onClick={() => setMenuOpen(false)}>Product</a>
            <a href="#workflow" onClick={() => setMenuOpen(false)}>How it works</a>
            <Link to="/pricing" onClick={() => setMenuOpen(false)}>Pricing</Link>
            <Link to="/about" onClick={() => setMenuOpen(false)}>About</Link>
            <Link className="q-nav-cta" to="/login" onClick={() => setMenuOpen(false)}>Sign in</Link>
          </div>
        </nav>
        <div className="q-hero-grid">
          <div className="q-hero-copy">
            <motion.div className="q-hero-center" initial={reduceMotion ? false : { y: 16, opacity: 1 }} animate={{ y: 0, opacity: 1 }} transition={{ duration: .65, ease: [.16, 1, .3, 1] }}>
              <span className="q-hero-dots" aria-hidden="true"><i /><i /><i /></span>
              <h1 id="q-hero-title"><span>From questions</span>{' '}<em>in English</em>{' '}<span>to SQL queries</span></h1>
              <p>Ask about your team’s data. Qurate writes and checks the SQL, then shows the answer as a chart or table.</p>
              <Link className="q-button-primary" to="/signup">Create an account</Link>
            </motion.div>
            <div className="q-hero-bottom">
              <span>Works with your data</span>
              <ul>
                <li><FaFileExcel aria-hidden="true" />Excel</li>
                <li><SiPostgresql aria-hidden="true" />PostgreSQL</li>
                <li><FaFileCsv aria-hidden="true" />CSV</li>
              </ul>
            </div>
          </div>
          <div className="q-cloud-scene">
            <img className="q-cloud-image" src="/art/qurate-sky.webp" alt="" width="1122" height="1402" fetchPriority="high" />
            <div className="q-cloud-footer">
              <div className="q-cloud-card" aria-live="polite" aria-atomic="true">
                <span className="q-cloud-glyph" aria-hidden="true">
                  {Array.from({ length: 9 }, (_, i) => <i key={i} className={i === 6 - sceneStep * 2 ? 'active' : ''} />)}
                </span>
                <div key={sceneStep} className="q-cloud-step">
                  <span className="sr-only">Step {sceneStep + 1} of {sceneSteps.length}. </span>
                  <strong>{sceneSteps[sceneStep].title}</strong>
                  <p>{sceneSteps[sceneStep].detail}</p>
                </div>
              </div>
              <div className="q-cloud-controls"><button type="button" onClick={previousStep} aria-label="Previous workflow step"><ArrowLeft size={17} /></button><button type="button" onClick={nextStep} aria-label="Next workflow step"><ArrowRight size={17} /></button></div>
            </div>
          </div>
        </div>
      </section>
      <section className="q-product-section" id="product" aria-labelledby="q-product-title">
        <div className="q-product-grid wrap">
          <div className="q-product-copy">
            <span className="q-section-top">Product demo</span>
            <h2 id="q-product-title">One question,<br /> <em>two ways to read it.</em></h2>
            <p>Which region led sales in the first quarter? Switch between the chart and the table to compare revenue and check the exact figures.</p>
            <Link to="/signup" className="q-inline-link">Create an account <ArrowRight size={17} /></Link>
          </div>
          <ProductPreview />
        </div>
      </section>
      <section className="q-workflow" id="workflow" aria-labelledby="q-workflow-title">
        <div className="q-product-grid wrap">
          <div className="q-product-copy">
            <span className="q-section-top">How it works</span>
            <h2 id="q-workflow-title">A closer look<br /> <em>at the SQL.</em></h2>
            <p>Import a spreadsheet and ask a question. Qurate selects the tables and columns you can access, then checks the SQL before running it.</p>
            <p>When a request changes your data, you can review the exact statement and decide whether to proceed.</p>
          </div>
          <figure className="q-sql">
            <figcaption><Database size={18} /> sales_q1</figcaption>
            <pre><code><b>SELECT</b> region, <b>SUM</b>(revenue){'\n'}  <b>FROM</b> sales_q1{'\n'} <b>GROUP BY</b> region{'\n'} <b>ORDER BY</b> <b>SUM</b>(revenue) <b>DESC</b>;</code></pre>
            <div><ShieldCheck size={18} /> Read-only query</div>
          </figure>
        </div>
      </section>
    </main>
    <footer className="q-site-footer closing">
      <div className="wrap">
        <Link to="/" className="q-site-logo"><Mark /> qurate.</Link>
        <div><Link to="/about">About</Link><Link to="/pricing">Pricing</Link><Link to="/login">Sign in</Link></div>
        <Link className="q-button-primary" to="/signup">Create an account</Link>
      </div>
    </footer>
  </div>;
}
