import { useState } from 'react';
import { Link } from 'react-router';
import { motion, useReducedMotion } from 'motion/react';
import './landing.css';
import { ArrowDown, ArrowRight, BarChart3, Check, Database, FileUp, Menu, ShieldCheck, Sparkles, Table2, X } from 'lucide-react';

const rows = [
  { region: 'North', revenue: '$62,400', growth: '+18.2%', width: '84%' },
  { region: 'West', revenue: '$48,900', growth: '+11.4%', width: '66%' },
  { region: 'South', revenue: '$41,700', growth: '+9.1%', width: '56%' },
];

function Mark() {
  return <span aria-hidden="true" className="q-mark"><span /><span /><span /></span>;
}

function ProductPreview() {
  const [view, setView] = useState<'chart' | 'table'>('chart');
  return (
    <div className="q-preview" aria-label="Illustrative Qurate product preview">
      <div className="q-preview-head">
        <div className="q-preview-brand"><Mark /> <span>Qurate</span></div>
        <span className="q-preview-status"><span /> Example workspace</span>
      </div>
      <div className="q-preview-body">
        <div className="q-preview-side" aria-hidden="true">
          <span className="q-preview-side-line active"><BarChart3 size={15} /> Analysis</span>
          <span className="q-preview-side-line"><Database size={15} /> Sources</span>
          <span className="q-preview-side-line"><Table2 size={15} /> Tables</span>
          <div className="q-preview-side-foot">SALES_Q1<br /><strong>3 regions</strong></div>
        </div>
        <div className="q-preview-main">
          <div className="q-preview-question"><span className="q-preview-prompt">YOU ASKED</span><p>Compare Q1 revenue by region.</p></div>
          <div className="q-preview-result-head"><div><span className="q-preview-prompt">RESULT / EXAMPLE DATA</span><h3>North leads this quarter</h3></div><span className="q-preview-rowcount">3 rows</span></div>
          <div className="q-preview-tabs" role="group" aria-label="Preview result format">
            <button type="button" aria-pressed={view === 'chart'} onClick={() => setView('chart')}>Chart</button>
            <button type="button" aria-pressed={view === 'table'} onClick={() => setView('table')}>Table</button>
          </div>
          {view === 'chart' ? <div className="q-chart" role="img" aria-label="Example revenue: North 62,400 dollars, West 48,900 dollars, South 41,700 dollars">
            {rows.map((row) => <div className="q-chart-row" key={row.region}><span>{row.region}</span><div className="q-chart-track"><span style={{ width: row.width }} /></div><strong>{row.revenue}</strong></div>)}
          </div> : <div className="q-table-wrap"><table className="q-result-table"><thead><tr><th>Region</th><th>Revenue</th><th>Growth</th></tr></thead><tbody>{rows.map((row) => <tr key={row.region}><td>{row.region}</td><td>{row.revenue}</td><td>{row.growth}</td></tr>)}</tbody></table></div>}
          <div className="q-preview-footer"><Check size={14} /> Query checked before execution <span>View SQL ↗</span></div>
        </div>
      </div>
    </div>
  );
}

export default function Landing() {
  const [menuOpen, setMenuOpen] = useState(false);
  const reduceMotion = Boolean(useReducedMotion());
  return <div className="q-site">
    <header className="q-site-nav">
      <Link to="/" className="q-site-logo" aria-label="Qurate home"><Mark /> Qurate</Link>
      <nav className={menuOpen ? 'q-site-links open' : 'q-site-links'} aria-label="Main navigation">
        <a href="#product" onClick={() => setMenuOpen(false)}>Product</a>
        <a href="#workflow" onClick={() => setMenuOpen(false)}>How it works</a>
        <Link to="/about" onClick={() => setMenuOpen(false)}>About</Link>
        <Link to="/login" onClick={() => setMenuOpen(false)}>Sign in</Link>
        <Link className="q-nav-cta" to="/signup" onClick={() => setMenuOpen(false)}>Start with your data <ArrowRight size={16} /></Link>
      </nav>
      <button type="button" className="q-menu-toggle" aria-label={menuOpen ? 'Close menu' : 'Open menu'} aria-expanded={menuOpen} onClick={() => setMenuOpen(!menuOpen)}>{menuOpen ? <X /> : <Menu />}</button>
    </header>
    <main>
      <section className="q-hero" aria-labelledby="q-hero-title">
        <div className="q-hero-grid">
          <motion.div className="q-hero-copy" initial={reduceMotion ? false : { opacity: 0, y: 28 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .7, ease: [.16, 1, .3, 1] }}>
            <span className="q-hero-index">01 / THE DATA WORKSPACE</span>
            <h1 id="q-hero-title">Answers from your data. <em>Without the query language.</em></h1>
            <p>Qurate turns plain-language questions into checked SQL, then gives your team the result as a table or chart. Upload a spreadsheet or work with your own tables.</p>
            <div className="q-hero-actions"><Link className="q-button-primary" to="/signup">Start with your data <ArrowRight size={18} /></Link><a className="q-button-text" href="#product">Explore the product <ArrowDown size={17} /></a></div>
            <div className="q-hero-proof"><ShieldCheck size={18} /><span>Data-changing requests are reviewed before they run.</span></div>
          </motion.div>
          <motion.div className="q-scene" aria-hidden="true" initial={reduceMotion ? false : { opacity: 0, x: 35, rotateY: -12 }} animate={{ opacity: 1, x: 0, rotateY: 0 }} transition={{ duration: 1.05, delay: .15, ease: [.16, 1, .3, 1] }}>
            <div className="q-scene-orbit orbit-one" /><div className="q-scene-orbit orbit-two" />
            <div className="q-scene-slab slab-back"><span>SCHEMA / SALES</span><i /></div>
            <div className="q-scene-slab slab-middle"><span>SELECT REGION, SUM(REVENUE)</span><i /><i /></div>
            <div className="q-scene-slab slab-front"><div className="q-slab-top"><span>RESULT 001</span><span>● LIVE PREVIEW</span></div><div className="q-slab-bars"><span /><span /><span /><span /><span /></div><div className="q-slab-baseline">NORTH <b>$62.4K</b></div></div>
            <span className="q-scene-caption">Question → Query → Answer</span>
          </motion.div>
        </div>
        <div className="q-hero-bottom"><span>BUILT FOR ANALYSTS AND THE TEAMS AROUND THEM</span><a href="#product">SCROLL TO EXPLORE <ArrowDown size={15} /></a></div>
      </section>
      <section className="q-product-section" id="product" aria-labelledby="q-product-title">
        <div className="q-section-top"><span>02 / THE PRODUCT</span><span>REAL INTERFACE. ILLUSTRATIVE DATA.</span></div>
        <div className="q-product-grid"><div className="q-product-copy"><h2 id="q-product-title">Ask the question. See the work.</h2><p>From a sentence to a result you can inspect. Qurate selects relevant schema, prepares SQL, checks the operation, and renders data in the format that fits the answer.</p><ul><li><Check size={17} /> Query and result in one place</li><li><Check size={17} /> Tables and charts from the same data</li><li><Check size={17} /> Confirmation for changes</li></ul><Link to="/signup" className="q-inline-link">Open your workspace <ArrowRight size={17} /></Link></div><ProductPreview /></div>
      </section>
      <section className="q-workflow" id="workflow" aria-labelledby="q-workflow-title"><div className="q-section-top"><span>03 / THE WORKFLOW</span><span>FROM SOURCE TO ANSWER</span></div><h2 id="q-workflow-title">Data work, in three moves.</h2><div className="q-workflow-grid"><article><span className="q-step-no">01</span><FileUp size={25} strokeWidth={1.5} /><h3>Bring a source</h3><p>Import a spreadsheet or work with tables in your Qurate database.</p></article><article><span className="q-step-no">02</span><Sparkles size={25} strokeWidth={1.5} /><h3>Ask naturally</h3><p>Describe what you need. Qurate prepares SQL against relevant schema and checks the request.</p></article><article><span className="q-step-no">03</span><BarChart3 size={25} strokeWidth={1.5} /><h3>Read the result</h3><p>Get a clear table or chart. Review an exact change before it touches your data.</p></article></div></section>
      <section className="q-final-cta"><span>04 / GET STARTED</span><h2>Put your next question to work.</h2><p>Start with your own data and see what Qurate can answer.</p><Link className="q-button-primary" to="/signup">Create an account <ArrowRight size={18} /></Link></section>
    </main>
    <footer className="q-site-footer"><Link to="/" className="q-site-logo"><Mark /> Qurate</Link><span>Natural language to data answers.</span><div><Link to="/about">About</Link><Link to="/login">Sign in</Link></div><small>© {new Date().getFullYear()} Qurate</small></footer>
  </div>;
}
