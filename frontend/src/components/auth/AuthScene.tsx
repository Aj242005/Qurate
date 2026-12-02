import { Database, ShieldCheck, Table2 } from 'lucide-react';
import './auth.css';

export default function AuthScene() {
  return <aside className="q-auth-story" aria-label="Qurate product example">
    <div className="q-auth-story-inner">
      <span className="q-auth-label">YOUR DATA WORKSPACE</span>
      <h2>One question.<br /><em>A clearer answer.</em></h2>
      <p>Bring a spreadsheet or use your tables. Ask in plain language, inspect the result, and confirm any change before it runs.</p>
      <div className="q-auth-sample" aria-label="Illustrative product workflow">
        <div><Database size={17} /><span>sales_q1</span><span>3 tables</span></div>
        <div><span className="q-auth-sample-prompt">“Which region led this quarter?”</span></div>
        <div><Table2 size={17} /><strong>North</strong><span>$62,400</span></div>
        <div><ShieldCheck size={17} /><span>Checked query</span><span>Example data</span></div>
      </div>
    </div>
  </aside>;
}
