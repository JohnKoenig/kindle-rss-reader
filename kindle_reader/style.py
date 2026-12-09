"""Inline stylesheet tuned for e-ink (Kindle Scribe Colorsoft).

Principles: pure white background, near-black text, thick borders instead of
shading, one restrained accent colour (dark enough to read on Colorsoft's muted
colour layer), big tap targets, no transitions, no hover effects, no fixed
positioning (which causes full-screen refreshes while scrolling).
"""

CSS = """
*{box-sizing:border-box;animation:none!important;transition:none!important}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:#fff;color:#000;font-family:Georgia,"Bookerly","Times New Roman",serif;line-height:1.5}
body.size-s{font-size:18px}body.size-m{font-size:22px}body.size-l{font-size:26px}body.size-xl{font-size:31px}
main{max-width:42em;margin:0 auto;padding:0 1em 2em}
a{color:#000}
h1{font-size:1.5em;line-height:1.25;margin:.6em 0 .2em}
h2{font-size:1.2em;margin:1.2em 0 .4em}
h3,h4{font-size:1.05em}
.top{display:flex;border-bottom:3px solid #000;font-family:Helvetica,Arial,sans-serif}
.top a{display:block;padding:.7em 1em;text-decoration:none;font-weight:bold;min-height:2.8em}
.top .home{flex:1}
.top .settings{border-left:2px solid #000}
.sub,.meta{font-family:Helvetica,Arial,sans-serif;font-size:.8em;color:#333}
.count{font-family:Helvetica,Arial,sans-serif;font-weight:bold;color:#0b3d91}
ul.rows,ol.items{list-style:none;margin:0;padding:0}
.rows li,.items li{border-bottom:2px solid #000}
.items li{display:flex;align-items:stretch}
.items .item{flex:1;min-width:0}
.mark{display:flex;align-items:center;margin:0 0 0 .4em}
.mark button{width:2.6em;height:2.6em;min-height:0;padding:0;margin:0;font-size:1.1em;border-width:2px;border-radius:50%;line-height:1}
.row{display:flex;align-items:center;padding:.75em .2em;min-height:3em;text-decoration:none}
.row .name{flex:1}
.row.unread .name{font-weight:bold}
h2.cat{border-bottom:3px solid #000;padding-bottom:.2em;font-family:Helvetica,Arial,sans-serif;font-size:1em;text-transform:uppercase;letter-spacing:.05em}
h2.cat a{text-decoration:none}
.item{display:block;padding:.8em .2em .9em;text-decoration:none}
.item .title{display:block;font-size:1.1em;line-height:1.3}
.unread .item .title{font-weight:bold}
.unread .item{border-left:6px solid #0b3d91;padding-left:.6em}
.read .item .title{color:#444}
.item .meta,.item .snippet{display:block;margin-top:.3em}
.item .snippet{font-size:.85em;color:#222}
.btn,button{display:inline-block;font:bold .9em Helvetica,Arial,sans-serif;color:#000;background:#fff;border:3px solid #000;border-radius:0;padding:.65em 1em;min-height:2.9em;text-decoration:none;margin:.25em .3em .25em 0;cursor:pointer;-webkit-appearance:none}
button.secondary{border-width:2px;font-weight:normal}
.btn.on,button.on{background:#000;color:#fff}
.pager{display:flex;justify-content:space-between;gap:.5em;margin:1em 0}
.pager .btn{flex:1;text-align:center}
.actions button{width:100%;margin:.4em 0}
.toolbar{display:flex;flex-wrap:wrap;align-items:center;margin:.6em 0;border-bottom:2px solid #000;padding-bottom:.4em}
form.inline{display:inline;margin:0}
.content{font-size:1em;line-height:1.6;word-wrap:break-word;overflow-wrap:break-word}
.content img{max-width:100%;height:auto;display:block;margin:.8em auto}
.content figure{margin:1em 0}.content figcaption{font-size:.8em;color:#333}
.content a{color:#0b3d91}
.content blockquote{margin:1em 0;padding-left:1em;border-left:4px solid #000}
.content pre{white-space:pre-wrap;font-size:.8em;border:2px solid #000;padding:.6em}
.content table{border-collapse:collapse;max-width:100%;display:block;overflow-x:auto}
.content td,.content th{border:1px solid #000;padding:.3em}
.embed a,.imglink{font-family:Helvetica,Arial,sans-serif;font-size:.85em}
.empty{font-size:1.1em;padding:2em 0;text-align:center}
.foot{text-align:center;margin-top:1.5em}
.choices .btn{min-width:6em;text-align:center}
.sample{border:2px solid #000;padding:1em}
.login label{display:block;margin:1em 0}
.login input{display:block;width:100%;font-size:1.1em;padding:.6em;border:3px solid #000;margin-top:.3em}
.error{color:#8b0000;font-weight:bold}
"""
