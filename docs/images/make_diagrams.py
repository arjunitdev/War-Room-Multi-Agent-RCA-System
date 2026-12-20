"""Draws the README diagrams as SVG, in a light and a dark version.

Run from the repo root:  python docs/images/make_diagrams.py docs/images
No packages needed. Edit the box text here, not in the SVG files.
"""
import sys, pathlib
OUT = pathlib.Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)

THEMES = {
 "light": dict(bg="#f5f4f0", panel="#ffffff", ink="#111111", sub="#5b5b57", line="#d9d6cc", arrow="#3a3a36",
               net="#2f6fde", db="#c2410c", code="#7c3aed", judge="#0f766e", gem="#b45309", soft_net="#eaf1fd", soft_db="#fdf0e8", soft_code="#f3edfd", soft_judge="#e6f4f2", soft_gem="#fdf5e6", accent="#111111", badge_ink="#ffffff"),
 "dark":  dict(bg="#0d1117", panel="#161b22", ink="#e6edf3", sub="#9aa4af", line="#30363d", arrow="#c9d1d9",
               net="#6ea8fe", db="#fb923c", code="#b794f6", judge="#2dd4bf", gem="#fbbf24", soft_net="#132238", soft_db="#2a1a10", soft_code="#211833", soft_judge="#0f2724", soft_gem="#2a210d", accent="#e6edf3", badge_ink="#0d1117"),
}
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

def esc(s): return s.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")

def box(x,y,w,h,t,fill,stroke,title,lines=(),mono=None,rx=14,tsize=17):
    s=[f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>']
    s.append(f'<text x="{x+18}" y="{y+30}" font-family="{SANS}" font-size="{tsize}" font-weight="600" fill="{t["ink"]}">{esc(title)}</text>')
    yy=y+30
    if mono:
        yy+=22; s.append(f'<text x="{x+18}" y="{yy}" font-family="{MONO}" font-size="12.5" fill="{t["sub"]}">{esc(mono)}</text>')
    for ln in lines:
        yy+=21; s.append(f'<text x="{x+18}" y="{yy}" font-family="{SANS}" font-size="13.5" fill="{t["sub"]}">{esc(ln)}</text>')
    return "\n".join(s)

def badge(x,y,n,t):
    return (f'<circle cx="{x}" cy="{y}" r="12" fill="{t["accent"]}"/>'
            f'<text x="{x}" y="{y+4.5}" text-anchor="middle" font-family="{SANS}" font-size="13" font-weight="700" fill="{t["badge_ink"]}">{n}</text>')

def arrow(pts,t,color=None,dash=False):
    d="M "+" L ".join(f"{a} {b}" for a,b in pts)
    c=color or t["arrow"]
    da=' stroke-dasharray="6 5"' if dash else ""
    return f'<path d="{d}" fill="none" stroke="{c}" stroke-width="1.8"{da} marker-end="url(#ah)"/>'

def label(x,y,txt,t,anchor="start",size=13):
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="{SANS}" font-size="{size}" fill="{t["sub"]}">{esc(txt)}</text>'

def defs(t):
    return (f'<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{t["arrow"]}"/></marker></defs>')

def architecture(t):
    W,H=1280,810
    s=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Sentinel architecture">',
       defs(t), f'<rect width="{W}" height="{H}" rx="20" fill="{t["bg"]}"/>',
       f'<text x="40" y="52" font-family="{SANS}" font-size="24" font-weight="700" fill="{t["ink"]}">How Sentinel is put together</text>',
       f'<text x="40" y="80" font-family="{SANS}" font-size="14.5" fill="{t["sub"]}">One FastAPI server, one SQLite file, four Gemini agents.</text>']
    # optional monitoring tool
    s.append(f'<rect x="940" y="22" width="280" height="60" rx="12" fill="none" stroke="{t["line"]}" stroke-width="1.5" stroke-dasharray="6 5"/>')
    s.append(f'<text x="958" y="49" font-family="{SANS}" font-size="15" font-weight="600" fill="{t["ink"]}">Your monitoring tool</text>')
    s.append(f'<text x="958" y="70" font-family="{SANS}" font-size="13" fill="{t["sub"]}">optional, sends real alerts</text>')
    s.append(arrow([(1080,82),(1080,158)],t,dash=True))
    # browser
    s.append(box(40,130,220,150,t,t["panel"],t["line"],"Browser",["About tab","Chaos Simulator tab","War Room tab"],mono="web/  (React 19 + Vite)"))
    # server
    s.append(f'<rect x="360" y="110" width="880" height="190" rx="18" fill="none" stroke="{t["ink"]}" stroke-width="1.6"/>')
    s.append(f'<text x="380" y="138" font-family="{SANS}" font-size="16" font-weight="700" fill="{t["ink"]}">Sentinel server (FastAPI)</text>')
    s.append(f'<text x="590" y="138" font-family="{MONO}" font-size="12.5" fill="{t["sub"]}">sentinel/app.py</text>')
    s.append(box(380,160,260,120,t,t["panel"],t["line"],"API",["scenarios, incidents,","troubleshoot"],mono="/api/*",tsize=16))
    s.append(box(670,160,240,120,t,t["panel"],t["line"],"Chaos simulator",["fires each alert","after its delay"],mono="fire_alerts()",tsize=16))
    s.append(box(940,160,280,120,t,t["panel"],t["line"],"Alert inbox",["tags each alert Database,","Network or Code"],mono="/webhook/trigger",tsize=16))
    # store
    s.append(box(940,360,280,100,t,t["panel"],t["line"],"Incident store",["SQLite, one table"],mono="sentinel/incidents/store.py",tsize=16))
    # agents
    s.append(f'<rect x="40" y="500" width="720" height="285" rx="18" fill="none" stroke="{t["line"]}" stroke-width="1.5" stroke-dasharray="7 6"/>')
    s.append(f'<text x="62" y="532" font-family="{SANS}" font-size="15" font-weight="600" fill="{t["ink"]}">Agents</text>')
    s.append(f'<text x="128" y="532" font-family="{MONO}" font-size="12.5" fill="{t["sub"]}">sentinel/agents/</text>')
    s.append(box(65,550,210,100,t,t["soft_db"],t["db"],"DBA",["sees only db logs"],mono="specialists.py",tsize=16))
    s.append(box(295,550,180,100,t,t["soft_net"],t["net"],"Network Engineer",["only network logs"],mono="specialists.py",tsize=15))
    s.append(box(525,550,210,100,t,t["soft_code"],t["code"],"Code Auditor",["sees only code logs"],mono="specialists.py",tsize=16))
    s.append(box(120,690,580,80,t,t["soft_judge"],t["judge"],"Judge",["reads the three reports and picks one root cause"],mono="judge.py",tsize=16))
    for cx in (170,385,630):
        s.append(arrow([(cx,650),(cx,688)],t))
    s.append(box(800,580,440,120,t,t["soft_gem"],t["gem"],"Google Gemini",["google-genai SDK, async calls, answers","checked against Pydantic schemas"],mono="sentinel/agents/gemini.py",tsize=16))
    s.append(arrow([(760,640),(798,640)],t,dash=True)); s.append(label(779,628,"calls",t,anchor="middle",size=12))
    # flows
    s.append(arrow([(260,190),(378,190)],t)); s.append(badge(319,190,1,t)); s.append(label(319,216,"fire scenario",t,anchor="middle"))
    s.append(arrow([(260,255),(378,255)],t)); s.append(label(319,245,"poll every 2 s",t,anchor="middle"))
    s.append(arrow([(640,220),(668,220)],t)); s.append(badge(654,196,2,t))
    s.append(arrow([(910,220),(938,220)],t)); s.append(badge(924,196,3,t))
    s.append(arrow([(1080,280),(1080,358)],t)); s.append(badge(1080,320,4,t)); s.append(label(1100,325,"save",t))
    s.append(arrow([(940,410),(600,410),(600,282)],t)); s.append(badge(600,350,5,t)); s.append(label(760,400,"read active incidents",t,anchor="middle"))
    s.append(arrow([(420,280),(420,498)],t)); s.append(badge(420,390,6,t)); s.append(label(404,380,"troubleshoot:",t,anchor="end")); s.append(label(404,397,"all three at once",t,anchor="end"))
    s.append(arrow([(500,690),(500,282)],t)); s.append(badge(500,460,7,t)); s.append(label(516,465,"verdict",t))
    s.append("</svg>")
    return "\n".join(s)

def timeline(t):
    W,H=1280,440
    s=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Zombie Transaction scenario timeline">',
       defs(t), f'<rect width="{W}" height="{H}" rx="20" fill="{t["bg"]}"/>',
       f'<text x="40" y="52" font-family="{SANS}" font-size="24" font-weight="700" fill="{t["ink"]}">One cascade, three alerts: the "Zombie Transaction" scenario</text>',
       f'<text x="40" y="80" font-family="{SANS}" font-size="14.5" fill="{t["sub"]}">The loudest alerts come last. T is the clock time written inside each alert&#8217;s logs (10:30:00, 10:30:10, 10:30:15).</text>']
    x0,x1,y=90,1190,190
    s.append(f'<line x1="{x0}" y1="{y}" x2="{x1}" y2="{y}" stroke="{t["line"]}" stroke-width="3"/>')
    def sx(sec): return x0+(x1-x0)*sec/15
    for sec in range(0,16,5):
        X=sx(sec); s.append(f'<line x1="{X}" y1="{y-8}" x2="{X}" y2="{y+8}" stroke="{t["line"]}" stroke-width="2"/>')
        s.append(f'<text x="{X}" y="{y-18}" text-anchor="middle" font-family="{MONO}" font-size="13" fill="{t["sub"]}">T+{sec}s</text>')
    ev=[(0,"code",t["code"],t["soft_code"],"Code: App-Exception-Log","CRITICAL","JSONDecodeError, thread exits","without closing its DB connection","root cause"),
        (10,"db",t["db"],t["soft_db"],"Database: DB-Connection-Warning","WARNING","15 connections asleep for > 10 s","holding locks; pool at 45/50","symptom"),
        (15,"net",t["net"],t["soft_net"],"Network: 503-Service-Unavailable","CRITICAL","no DB connections left in the pool","users start seeing errors","symptom")]
    for i,(sec,_,c,soft,title,sev,l1,l2,role) in enumerate(ev):
        X=sx(sec); s.append(f'<circle cx="{X}" cy="{y}" r="11" fill="{c}"/>')
        bx=40+i*430; by=y+50; cx=bx+170
        s.append(f'<path d="M {X} {y+11} L {X} {y+28} L {cx} {y+28} L {cx} {by}" fill="none" stroke="{c}" stroke-width="2"/>')
        sw = 3 if role=="root cause" else 1.5
        s.append(f'<rect x="{bx}" y="{by}" width="340" height="150" rx="14" fill="{soft}" stroke="{c}" stroke-width="{sw}"/>')
        s.append(f'<text x="{bx+18}" y="{by+30}" font-family="{SANS}" font-size="15.5" font-weight="600" fill="{t["ink"]}">{esc(title)}</text>')
        s.append(f'<text x="{bx+18}" y="{by+54}" font-family="{MONO}" font-size="12.5" fill="{c}">{sev}</text>')
        s.append(f'<text x="{bx+18}" y="{by+80}" font-family="{SANS}" font-size="13.5" fill="{t["sub"]}">{esc(l1)}</text>')
        s.append(f'<text x="{bx+18}" y="{by+100}" font-family="{SANS}" font-size="13.5" fill="{t["sub"]}">{esc(l2)}</text>')
        rc = t["ink"] if role=="root cause" else t["sub"]
        s.append(f'<text x="{bx+18}" y="{by+132}" font-family="{SANS}" font-size="13.5" font-weight="700" fill="{rc}">{"Judge: root cause" if role=="root cause" else "Judge: downstream symptom"}</text>')
    s.append("</svg>")
    return "\n".join(s)

for name,fn in (("architecture",architecture),("cascade-timeline",timeline)):
    for theme,t in THEMES.items():
        (OUT/f"{name}-{theme}.svg").write_text(fn(t)+"\n")
print("done")
