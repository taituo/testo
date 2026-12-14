"""Retro (C64-style) diagrams for the Testo site. Writes docs/img/*.svg and an inline-ready dict."""
import json, sys
S = 1.25                      # scale from layout units to SVG units
CH = 0.4                      # VT323 advance per em
NAME, SUB, LAB = 22, 18, 17   # font sizes
C = dict(bg='#0b0820', box='#1b1540', edge='#6c5eb5', ink='#ffffff', dim='#b9b2ec',
         yel='#e0d96b', shadow='#000000', zone='#231b52')

def t(v): return round(v * S, 1)

def text(x, y, s, size, fill, anchor='middle', weight=None):
    return (f'<text x="{t(x)}" y="{t(y)}" font-size="{size}" fill="{fill}" text-anchor="{anchor}"'
            f' font-family="VT323, monospace">{esc(s)}</text>')

def esc(s): return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

def box(x, y, w, h, name, lines=(), accent=False, problems=None):
    fill, stroke, ink, dim = (C['yel'], C['yel'], C['bg'], '#2a2440') if accent else (C['box'], C['edge'], C['ink'], C['dim'])
    out = [f'<rect x="{t(x)+6}" y="{t(y)+6}" width="{t(w)}" height="{t(h)}" fill="{C["shadow"]}"/>',
           f'<rect x="{t(x)}" y="{t(y)}" width="{t(w)}" height="{t(h)}" fill="{fill}" stroke="{stroke}" stroke-width="2"/>']
    cx = x + w / 2
    out.append(text(cx, y + 24, name, NAME, ink))
    for i, l in enumerate(lines):
        out.append(text(cx, y + 40 + 16 * i, l, SUB, dim))
    if problems is not None:
        avail = t(w) - 16
        for s, size in [(name, NAME)] + [(l, SUB) for l in lines]:
            if len(s) * size * CH > avail: problems.append(f'too wide: {s!r} {len(s)*size*CH:.0f}>{avail:.0f}')
    return '\n'.join(out)

def zone(x, y, w, h, name):
    return '\n'.join([f'<rect x="{t(x)}" y="{t(y)}" width="{t(w)}" height="{t(h)}" fill="{C["zone"]}" stroke="{C["edge"]}" stroke-width="2" stroke-dasharray="6 4"/>',
                      text(x + 16, y + 22, name, NAME, C['yel'], anchor='start')])

def path(d, arrow=False):
    # d uses layout units: list of (cmd, nums...)
    parts = []
    for tok in d.split():
        parts.append(tok if tok.isalpha() else str(t(float(tok))))
    me = ' marker-end="url(#ah)"' if arrow else ''
    return f'<path d="{" ".join(parts)}" fill="none" stroke="{C["edge"]}" stroke-width="2.5"{me}/>'

def label(x, y, s, anchor='start'):
    return text(x, y, s, LAB, C['dim'], anchor=anchor)

def svg(H, title, body):
    W = t(760)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {t(H)}" role="img" aria-label="{esc(title)}">'
            f'<defs><marker id="ah" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">'
            f'<path d="M0 0L10 5L0 10z" fill="{C["yel"]}"/></marker></defs>'
            f'<rect width="100%" height="100%" fill="{C["bg"]}"/>'
            + text(24, 34, title.upper(), 26, C['ink'], anchor='start') + body + '</svg>')

P = []
# ---------- 1. architecture
a = [
 path('M 136 112 V 132 H 380'), path('M 624 112 V 132 H 380'), path('M 380 112 V 150', True),
 path('M 380 208 V 246', True), path('M 380 304 V 342', True),
 path('M 119 432 V 468 H 206'), path('M 293 432 V 468 H 206'), path('M 206 468 V 486', True),
 path('M 467 432 V 486', True), path('M 650 432 V 486', True),
 path('M 206 544 V 564 H 650'), path('M 467 544 V 564'), path('M 650 544 V 564'), path('M 380 564 V 582', True),
 path('M 210 620 H 12 V 84 H 22', True),
 box(24, 56, 224, 56, 'Internal repos', ['GitLab, Gitea, Gerrit'], problems=P),
 box(268, 56, 224, 56, 'External repos', ['GitHub, GitLab SaaS'], problems=P),
 box(512, 56, 224, 56, 'UI, CLI, agents', ['Kiro, Claude Code, people'], problems=P),
 label(150, 127, 'events: webhook or poll'),
 box(210, 152, 340, 56, 'Testo API', ['run registry, VCS adapters, gates'], problems=P),
 label(392, 232, 'start run'),
 box(210, 248, 340, 56, 'Temporal', ['TestRun + Triage, one run_id'], problems=P),
 label(392, 328, 'one Job per runner and shard'),
 zone(24, 344, 712, 104, 'KUBERNETES JOBS, ONE NAMESPACE PER PRODUCT'),
 box(40, 376, 158, 56, 'Robot', ['existing suites'], problems=P),
 box(214, 376, 158, 56, 'pytest', ['new + testmon'], problems=P),
 box(388, 376, 158, 56, 'Locust', ['master + workers'], problems=P),
 box(562, 376, 158, 56, 'Agentic', ['pytest + OTel'], problems=P),
 box(126, 488, 160, 56, 'ReportPortal', ['functional'], problems=P),
 box(387, 488, 160, 56, 'Prometheus', ['load metrics'], problems=P),
 box(570, 488, 160, 56, 'Langfuse', ['traces, evals'], problems=P),
 label(392, 578, 'summaries collected by Temporal'),
 label(24, 612, 'verdict back to the commit'),
 box(210, 584, 340, 72, 'Testo DB + version matrix', ['runs, parts, findings', 'version, how tested, verdict'], accent=True, problems=P),
]
arch = svg(680, 'Every result flows back to one matrix', '\n'.join(a))

# ---------- 2. workflow tree
w = [
 path('M 134 112 V 132 H 626 V 112'), path('M 380 112 V 150', True),
 path('M 380 208 V 236'), path('M 107 236 H 653'),
 *[path(f'M {x} 236 V 262', True) for x in (107, 289, 471, 653)],
 path('M 380 440 V 460'), path('M 88 460 H 672'),
 *[path(f'M {x} 460 V 478', True) for x in (88, 234, 380, 526, 672)],
 box(24, 56, 220, 56, 'ProductWatcher', ['entity, continue-as-new'], problems=P),
 box(270, 56, 220, 56, 'Testo API', ['webhooks, UI, agents'], problems=P),
 box(516, 56, 220, 56, 'Nightly Schedule', ['full regression'], problems=P),
 label(392, 146, 'start · workflow ID = run_id'),
 box(210, 152, 340, 56, 'TestRun (parent)', ['select, fan out, collect, gate'], accent=True, problems=P),
 box(24, 264, 166, 72, 'PrepareEnv', ['site queue', 'memoized by hash'], problems=P),
 box(206, 264, 166, 72, 'RunPart x N', ['site queue', 'one per shard'], problems=P),
 box(388, 264, 166, 72, 'LoadTest', ['load node pool', 'Locust + metrics'], problems=P),
 box(570, 264, 166, 72, 'Triage', ['outlives the run', 'waits for approval'], problems=P),
 label(24, 376, 'separate tree, same rules'),
 box(210, 384, 340, 56, 'Discover', ['system model, per version'], problems=P),
 box(24, 480, 128, 56, 'Contracts', ['OpenAPI diff'], problems=P),
 box(170, 480, 128, 56, 'CrawlUI', ['Playwright'], problems=P),
 box(316, 480, 128, 56, 'MapTraces', ['OTel traces'], problems=P),
 box(462, 480, 128, 56, 'BuildModel', ['merge map'], problems=P),
 box(608, 480, 128, 56, 'Propose', ['tests as a PR'], problems=P),
]
wf = svg(560, 'A thin parent fans out to children', '\n'.join(w))

# ---------- 3. edge topology
e = [
 zone(24, 56, 712, 104, 'CENTRAL CONTROL PLANE'),
 box(40, 88, 216, 56, 'Testo API + DB', ['runs, gates, matrix'], problems=P),
 box(272, 88, 216, 56, 'Temporal', ['namespace per product'], problems=P),
 box(504, 88, 216, 56, 'Result tools', ['ReportPortal, Langfuse'], problems=P),
 path('M 107 248 V 200 H 653 V 248'), path('M 289 248 V 200'), path('M 471 248 V 200'), path('M 380 200 V 162', True),
 label(392, 186, 'outbound only · mTLS · poll tasks, upload results'),
 box(24, 248, 166, 72, 'Main cluster', ['Jobs, node pools', 'results direct'], problems=P),
 box(206, 248, 166, 72, 'Lab cluster', ['K3s near its SUT', 'direct or buffered'], problems=P),
 box(388, 248, 166, 72, 'Edge site', ['one Linux box', 'buffer, upload later'], problems=P),
 box(570, 248, 166, 72, 'Hardware lab', ['devices attached', 'buffer, upload later'], problems=P),
 label(380, 352, 'each site runs its own worker and tests what it can reach', anchor='middle'),
]
edge = svg(372, 'Sites connect out. Nothing connects in.', '\n'.join(e))

if P:
    print('\n'.join(P)); sys.exit(1)
out = {'architecture': arch, 'workflows': wf, 'edge': edge}
json.dump(out, open('/tmp/diagrams.json', 'w'))
for k, v in out.items():
    open(f'/home/claude/testo/docs/img/{k}.svg', 'w').write(v)
print('ok')
