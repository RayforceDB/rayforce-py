---
template: home.html
---

<section class="hero rf-screen" aria-labelledby="hero-title" markdown>
<div class="hero-art" aria-hidden="true"></div>
<div class="hero-glow" aria-hidden="true"></div>
<div class="rf-container hero-layout" markdown>

<div class="hero-copy">
<p class="rf-kicker"><span></span> Open source · Python · Zero dependencies</p>
<h1 id="hero-title">Experience database<br><em>like never before.</em></h1>
<p class="hero-lede">Get sub-millisecond <a href="https://rayforcedb.com">RayforceDB</a> performance on analytical workloads through columnar storage and SIMD vectorization — all while writing beautiful, Pythonic code.</p>
<div class="hero-actions">
<a class="rf-button rf-button--primary" href="content/get-started/overview.html">Get started <span>↗</span></a>
<a class="rf-button rf-button--cloud" href="#playground" onclick="scrollToPylab(); return false;">Try in browser</a>
<a class="rf-button rf-button--quiet" href="content/documentation/overview.html">Docs</a>
</div>
</div>

<div class="hero-console hero-console--code" markdown>
<div class="console-bar">
<div class="console-dots" aria-hidden="true"><i></i><i></i><i></i></div>
<span>group_by.py</span>
<span class="console-status"><i></i> pip install rayforce-py</span>
</div>
<div class="demo-code" markdown>

```python
from rayforce import Table, Column

result = (
    table
    .select(
        total=Column("amount").sum(),
        active_total=Column("amount").where(Column("status") == "active").sum(),
        count=Column("amount").count(),
    )
    .by("category")
    .execute()
)
```

</div>
<div class="demo-foot">
<span>Runs on the RayforceDB C core</span>
<a href="content/documentation/query-guide/overview.html">Query guide ↗</a>
</div>
</div>

</div>

<div class="hero-foot rf-container">
<p>Find Rayforce-Py</p>
<div class="hero-socials" aria-label="Rayforce-Py links">
<a href="https://github.com/RayforceDB/rayforce-py" target="_blank" rel="noopener">GitHub</a>
<a href="https://pypi.org/project/rayforce-py/" target="_blank" rel="noopener">PyPI</a>
<a href="https://rayforcedb.zulipchat.com/#narrow/channel/549008-Discuss" target="_blank" rel="noopener">Zulip</a>
<a href="content/license.html">MIT License</a>
</div>
</div>
</section>

<section id="features" class="capabilities rf-screen">
<div class="rf-container capabilities-layout">
<div class="capabilities-intro reveal">
<p class="rf-kicker"><span></span> Why Rayforce-Py</p>
<h2>Native speed.<br>Pythonic code.</h2>
<p>Everything RayforceDB can do, through a chainable Python API that talks to the engine's C API directly.</p>
</div>

<div class="capability-list">
<a class="capability reveal" href="content/get-started/technical-details.html">
<span>01</span><div><h3>Zero overhead</h3><p>Performance is on par with native RayforceDB. Direct C API integration minimizes latency between Python and the runtime engine.</p></div><i>↗</i>
</a>
<a class="capability reveal" href="content/get-started/benchmarks.html">
<span>02</span><div><h3>Performance</h3><p>Blazingly fast query execution through columnar storage and SIMD vectorization, with consistent sub-millisecond latency on analytical workloads.</p></div><i>↗</i>
</a>
<a class="capability reveal" href="content/documentation/query-guide/overview.html">
<span>03</span><div><h3>Pythonic syntax</h3><p>Chainable query syntax that feels natural. Write expressive data transformations with zero learning curve.</p></div><i>↗</i>
</a>
<a class="capability reveal" href="content/documentation/plugins/kdb.html">
<span>04</span><div><h3>Plugin ecosystem</h3><p>Embedded plugins for SQL, Parquet, PyArrow, Pandas, Polars, and KDB+, with ongoing expansion.</p></div><i>↗</i>
</a>
<a class="capability reveal" href="content/documentation/IPC.html">
<span>05</span><div><h3>TCP servers</h3><p>Execute queries over TCP with low latency. Deploy servers, organize data in a distributed manner, and build distributed data processing applications.</p></div><i>↗</i>
</a>
</div>
</div>
</section>

<section id="playground" class="query rf-screen">
<div class="rf-container query-head reveal">
<div>
<p class="rf-kicker"><span></span> Playground</p>
<h2>Rayforce-Py<br>in your browser.</h2>
</div>
<p>No installation required. Complete Python and WASM runtime embedded directly into your browser.</p>
</div>

<div class="rf-container query-workbench reveal">
<div class="pylab-container" id="pylab-container">
<div class="pylab-placeholder" id="pylab-placeholder">
<button class="rf-button rf-button--primary" type="button" onclick="loadPylab()">Try now</button>
</div>
</div>
</div>
</section>

<section class="open-source rf-screen">
<div class="rf-container open-layout reveal">
<p class="rf-kicker"><span></span> Open source · MIT</p>
<h2>Get started<br>in seconds.</h2>
<p>Rayforce-Py is open source under the MIT license. Install, import, and run your first query today.</p>
<div class="open-actions">
<a class="rf-button rf-button--primary" href="content/get-started/overview.html">Get started <span>↗</span></a>
<a class="rf-button rf-button--quiet" href="https://github.com/RayforceDB/rayforce-py" target="_blank" rel="noopener">View on GitHub</a>
</div>
<div class="open-stats">
<div><strong>1.0×</strong><span>Rayforce-Py · relative time</span></div>
<div><strong>2.6×</strong><span>Polars</span></div>
<div><strong>6.7×</strong><span>Pandas</span></div>
</div>
</div>
</section>

<footer class="footer landing-footer">
<div class="rf-container footer-grid">
<div class="footer-brand">
<img src="assets/logo_light_full.svg" alt="RayforceDB" width="172" height="58">
<p>Python bindings for RayforceDB — columnar analytics at native speed.</p>
</div>
<div class="footer-column"><span>DOCUMENTATION</span><a href="content/get-started/overview.html">Getting started</a><a href="content/documentation/overview.html">Documentation</a><a href="content/get-started/benchmarks.html">Benchmarks</a><a href="content/documentation/FAQ.html">FAQ</a></div>
<div class="footer-column"><span>PROJECT</span><a href="https://github.com/RayforceDB/rayforce-py" target="_blank" rel="noopener">GitHub</a><a href="https://pypi.org/project/rayforce-py/" target="_blank" rel="noopener">PyPI</a><a href="content/CHANGELOG.html">Changelog</a><a href="https://github.com/RayforceDB/rayforce-py/issues" target="_blank" rel="noopener">Issues</a><a href="content/license.html">MIT License</a></div>
<div class="footer-column"><span>ECOSYSTEM</span><a href="https://rayforcedb.com" target="_blank" rel="noopener">RayforceDB</a><a href="https://rs.rayforcedb.com" target="_blank" rel="noopener">Rayforce-RS</a><a href="https://vscode.rayforcedb.com" target="_blank" rel="noopener">VS Code extension</a><a href="https://rayforcedb.zulipchat.com/#narrow/channel/549008-Discuss" target="_blank" rel="noopener">Zulip community</a></div>
</div>
<div class="rf-container footer-bottom"><span>© 2026 RayforceDB</span><span>MIT licensed</span></div>
</footer>

<script>
function loadPylab() {
  var container = document.getElementById('pylab-container');
  var placeholder = document.getElementById('pylab-placeholder');
  placeholder.textContent = 'Loading...';
  var iframe = document.createElement('iframe');
  iframe.src = 'https://pylab.rayforcedb.com';
  iframe.className = 'pylab-iframe';
  iframe.allow = 'clipboard-read; clipboard-write';
  iframe.onload = function() {
    placeholder.style.display = 'none';
    iframe.style.display = 'block';
  };
  container.appendChild(iframe);
}

function scrollToPylab() {
  var container = document.getElementById('pylab-container');
  container.scrollIntoView({ behavior: 'smooth', block: 'center' });
  if (!container.querySelector('iframe')) loadPylab();
}
</script>
