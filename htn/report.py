import html
import json


def evidence_html(leak: dict, result: dict, audit_head: str) -> str:
    e = html.escape
    rows = "".join(
        f"<tr><td>{e(str(r['name']))}</td><td>{r['matches']}</td><td>{r['mismatches']}</td>"
        f"<td>{r['z']}</td><td>{r['posterior']}</td><td>{r['p_value_bonferroni']:.2e}</td></tr>"
        for r in result.get("ranking", [])[:10])
    acc = ", ".join(e(str(a["name"])) for a in result.get("accused", [])) or "none (inconclusive)"
    likely = ", ".join(e(str(a["name"])) for a in result.get("likely", []))
    if likely:
        acc += f" &middot; <b>Likely (weaker evidence):</b> {likely}"
    ht = "".join(f"<li>{e(str(h['kind']))}: <code>{e(h['value'])}</code> &rarr; "
                 f"{e(str(h.get('name')))}</li>" for h in result.get("honeytoken_hits", [])) \
        or "<li>none found</li>"
    return f"""<!doctype html><meta charset=utf-8><title>Leak evidence #{leak['id']}</title>
<style>body{{font:15px/1.5 system-ui;max-width:860px;margin:2rem auto;padding:0 1rem}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #ccc;padding:4px 8px;text-align:left}}
code{{background:#f3f3f3;padding:1px 4px}}.box{{background:#fff7e0;border:1px solid #e5c76b;padding:.6rem 1rem}}</style>
<h1>Leak attribution report #{leak['id']}</h1>
<p>Generated {e(leak['ts'])} &middot; document {leak['doc_id']} revision {leak['rev']}<br>
Leaked-text SHA-256: <code>{e(leak['text_sha256'])}</code><br>
Audit-chain head: <code>{e(audit_head)}</code></p>
<h2>Verdict</h2><p><b>Accused by wording fingerprint:</b> {acc}</p>
<p>Readable slots in excerpt: {result.get('n_observed')} (needed ~{result.get('slots_needed_noise_free')}
for the configured false-accusation rate). Decision threshold z &ge; {result.get('threshold_z')}.</p>
<h2>Honeytoken evidence</h2><ul>{ht}</ul>
<h2>Top candidates</h2>
<table><tr><th>Recipient</th><th>Matches</th><th>Mismatches</th><th>z</th><th>Posterior</th><th>p (Bonferroni)</th></tr>{rows}</table>
<p class=box>This is probabilistic technical evidence. Treat it as a lead for investigation, not proof of guilt;
corroborate with access logs and legal/HR process.</p>"""


def to_json(result):
    return json.dumps(result, indent=2, default=str)
