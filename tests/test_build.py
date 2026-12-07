import hashlib
import re
import shutil
from pathlib import Path
from urllib.parse import unquote

import pytest

from dokk import DokkError
from dokk.build import build
from dokk.cli import main

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "basic"
EVIL = "<script>alert(1)</script>"


def _files(out: Path) -> list[str]:
    return sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())


@pytest.fixture
def example(tmp_path: Path) -> Path:
    root = tmp_path / "basic"
    shutil.copytree(EXAMPLE, root, ignore=shutil.ignore_patterns("dist", ".dokk"))
    return root


def test_example_output_files(example: Path) -> None:
    out = build(example, search=False).out_dir
    files = _files(out)
    assert [f for f in files if f.endswith(".md")] == [
        "getting-started.md",
        "getting-started/configuration.md",
        "getting-started/install.md",
        "guides/advanced/deep/nested.md",
        "guides/components.md",
        "guides/markdown.md",
        "guides/secret.md",
        "guides/writing.md",
        "index.md",
        "reference.md",
        "reference/café-ünïcode.md",
    ]
    assert [f for f in files if not f.startswith("_dokk/") and not f.endswith(".md")] == [
        ".nojekyll",
        "404.html",
        "getting-started/configuration/index.html",
        "getting-started/index.html",
        "getting-started/install/index.html",
        "guides/advanced/deep/nested/index.html",
        "guides/components/index.html",
        "guides/img/diagram.png",
        "guides/markdown/index.html",
        "guides/secret/index.html",  # hidden from the menu, still built
        "guides/writing/index.html",
        "index.html",
        "logo.svg",  # from public/
        "reference/café-ünïcode/index.html",
        "reference/index.html",
        "robots.txt",
        "sitemap.xml",
    ]
    for asset in (
        "dokk.css",
        "dokk.js",
        "pygments.css",
        "vendor/basecoat/basecoat-vega.cdn.min.css",
    ):
        assert f"_dokk/{asset}" in files


def test_drafts_flag(example: Path) -> None:
    out = build(example, search=False, drafts=True).out_dir
    assert (out / "reference/draft/index.html").is_file()


def test_current_page_and_open_submenu(example: Path) -> None:
    html = (
        build(example, search=False).out_dir / "guides/advanced/deep/nested/index.html"
    ).read_text(encoding="utf-8")
    assert re.search(r'href="/guides/advanced/deep/nested/"\s*aria-current="page"', html)
    assert html.count('aria-current="page"') == 2  # menu item + breadcrumb
    assert len(re.findall(r"<details[^>]*\sopen", html)) == 2
    assert "secret" not in html.split("</aside>")[0]


def test_script_title_is_escaped_everywhere(make_site) -> None:
    root = make_site(
        {
            "index.md": "Home",
            "evil/index.md": f"---\ntitle: '{EVIL}'\ndescription: '\"{EVIL}'\n---\n",
            "evil/page.md": f"---\ntitle: '{EVIL}'\nsidebar:\n  badge: '{EVIL}'\n---\n",
            "evil/sub/deep.md": f"---\ntitle: '{EVIL}'\n---\n",
        }
    )
    out = build(root).out_dir
    for rel in ("evil/index.html", "evil/page/index.html", "evil/sub/deep/index.html"):
        html = (out / rel).read_text(encoding="utf-8")
        assert "<script>alert" not in html, rel
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    html = (out / "evil/index.html").read_text(encoding="utf-8")
    assert '<meta name="description" content="&#34;&lt;script&gt;' in html
    assert "<title>&lt;script&gt;" in html


def test_base_path_prefixes_every_internal_url(example: Path) -> None:
    toml = example / "dokk.toml"
    toml.write_text(
        toml.read_text(encoding="utf-8").replace(
            "https://example.com/", "https://example.com/repo/"
        ),
        encoding="utf-8",
    )
    out = build(example, search=False).out_dir
    urls = set()
    for f in out.rglob("*.html"):
        urls |= set(re.findall(r'(?:href|src)="(/[^"]*)"', f.read_text(encoding="utf-8")))
    assert urls, "no internal URLs found"
    assert {u for u in urls if not u.startswith("/repo/")} == set()
    assert "/repo/_dokk/dokk.css" in urls


@pytest.mark.parametrize("site_url", ["https://example.com/", "https://example.com/repo/"])
def test_every_internal_url_resolves(example: Path, site_url: str) -> None:
    toml = example / "dokk.toml"
    toml.write_text(
        toml.read_text(encoding="utf-8").replace("https://example.com/", site_url), encoding="utf-8"
    )
    result = build(example, search=False)
    cfg, out = result.cfg, result.out_dir
    missing = set()
    for page in out.rglob("*.html"):
        for url in re.findall(r'(?:href|src)="(/[^"#]*)', page.read_text(encoding="utf-8")):
            assert url.startswith(cfg.base_path + "/"), (page, url)
            target = out / unquote(url[len(cfg.base_path) + 1 :])
            if not (target.is_file() or (target / "index.html").is_file()):
                missing.add(url)
    assert missing == set()


def test_heading_ids_do_not_clash_with_layout(example: Path) -> None:
    html = (build(example, search=False).out_dir / "guides/markdown/index.html").read_text(
        encoding="utf-8"
    )
    ids = re.findall(r'\sid="([^"]+)"', html)
    assert len(ids) == len(set(ids))


def test_skip_link_targets_main(example: Path) -> None:
    html = (build(example, search=False).out_dir / "index.html").read_text(encoding="utf-8")
    assert '<a class="dk-skip" href="#dk-main">' in html
    assert '<main id="dk-main"' in html


def test_build_is_deterministic(example: Path, tmp_path: Path) -> None:
    def digest() -> dict[str, str]:
        out = build(example, search=False).out_dir
        return {f: hashlib.sha256((out / f).read_bytes()).hexdigest() for f in _files(out)}

    first = digest()
    assert digest() == first


def test_unknown_directive_fails_build_with_file_and_line(make_site, capsys) -> None:
    root = make_site({"index.md": "---\ntitle: Home\n---\n\n:::nope\nx\n:::\n"})
    assert main(["build", "--root", str(root)]) == 1
    assert "index.md: line 5: unknown directive ':::nope'" in capsys.readouterr().err


def test_public_dir_copied_to_root(make_site) -> None:
    root = make_site({"index.md": "Home"})
    (root / "public").mkdir()
    (root / "public" / "CNAME").write_text("docs.example.com", encoding="utf-8")
    assert (build(root).out_dir / "CNAME").read_text(encoding="utf-8") == "docs.example.com"


def test_custom_404_page(make_site) -> None:
    root = make_site({"index.md": "Home", "404.md": "# Lost\n\nNothing here."})
    out = build(root).out_dir
    html = (out / "404.html").read_text(encoding="utf-8")
    assert "<h1>Lost</h1>" in html and "Nothing here." in html
    assert not (out / "404").exists()


def test_user_template_overrides_builtin(make_site) -> None:
    root = make_site({"index.md": "Home"})
    (root / "templates" / "partials").mkdir(parents=True)
    (root / "templates" / "partials" / "pager.html.jinja").write_text(
        "<p>CUSTOM PAGER</p>", encoding="utf-8"
    )
    assert "CUSTOM PAGER" in (build(root).out_dir / "index.html").read_text(encoding="utf-8")


def test_site_logos_replace_the_builtin_ones(make_site) -> None:
    root = make_site({"index.md": '::model[Acme L]{icon="acme"}\n'})
    (root / "templates" / "partials").mkdir(parents=True)
    (root / "templates" / "partials" / "logos.html.jinja").write_text(
        "{% set logos = {'acme': '<path id=\"acme\"/>', 'huggingface': ''} %}"
        "{% macro logo(name) %}<svg>{{ logos[name] | safe }}</svg>{% endmacro %}",
        encoding="utf-8",
    )
    html = (build(root).out_dir / "index.html").read_text(encoding="utf-8")
    assert '<span class="dk-model-avatar"><svg><path id="acme"/></svg></span>' in html


def test_head_partial_adds_tags_to_every_page(make_site) -> None:
    root = make_site({"index.md": "Home", "guide.md": "# Guide"})
    (root / "templates" / "partials").mkdir(parents=True)
    (root / "templates" / "partials" / "head.html.jinja").write_text(
        '<meta name="google-site-verification" content="abc">', encoding="utf-8"
    )
    out = build(root).out_dir
    for page in ("index.html", "guide/index.html", "404.html"):
        html = (out / page).read_text(encoding="utf-8")
        meta = '<meta name="google-site-verification" content="abc">'
        assert meta in html and html.index(meta) < html.index("</head>"), page


def test_cli_build_and_error(make_site, capsys: pytest.CaptureFixture[str]) -> None:
    root = make_site({"a_b.md": "A", "a-b.md": "B"})
    assert main(["build", "--root", str(root)]) == 1
    assert "route /a-b/ is produced by both" in capsys.readouterr().err


def test_cli_init_then_build(tmp_path: Path) -> None:
    assert main(["init", "--root", str(tmp_path)]) == 0
    workflow = (tmp_path / ".github" / "workflows" / "docs.yml").read_text(encoding="utf-8")
    assert "actions/deploy-pages@v5" in workflow and "dokk check" in workflow
    assert "      url: ${{ steps.deployment.outputs.page_url }}\n    steps:" in workflow
    assert "path: .dokk/build" in workflow
    assert (tmp_path / ".gitignore").read_text(
        encoding="utf-8"
    ) == ".dokk/\n"  # covers the build output
    assert main(["build", "--root", str(tmp_path)]) == 0
    assert (tmp_path / ".dokk" / "build" / "index.html").is_file()
    assert main(["init", "--root", str(tmp_path)]) == 1  # refuses to overwrite


def test_cli_init_in_an_existing_project_adds_to_its_gitignore(tmp_path: Path) -> None:
    (tmp_path / ".gitignore").write_text("__pycache__/", encoding="utf-8")
    assert main(["init", "--root", str(tmp_path)]) == 0
    assert (tmp_path / ".gitignore").read_text(encoding="utf-8") == "__pycache__/\n.dokk/\n"
    assert (tmp_path / "dokk.toml").is_file()
    (tmp_path / "dokk.toml").unlink()  # again: .dokk/ is not added twice
    assert main(["init", "--root", str(tmp_path)]) == 1  # docs/index.md exists


def test_parallel_markdown_matches_serial(example: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import dokk.build as build_module

    def snapshot(parallel: bool = False) -> dict[str, bytes]:
        out = build(example, search=False, parallel=parallel).out_dir
        return {f: (out / f).read_bytes() for f in _files(out)}

    # A user override that needs the template globals, which workers must have too.
    builtin = Path(build_module.__file__).parent / "templates/components/callout.html.jinja"
    override = example / "templates/components/callout.html.jinja"
    override.parent.mkdir(parents=True)
    override.write_text(
        builtin.read_text(encoding="utf-8")
        + "<i data-test=\"{{ url('/') }}{{ site.title }}\"></i>",
        encoding="utf-8",
    )
    serial = snapshot()
    assert any(b"data-test=" in html for html in serial.values())
    monkeypatch.setattr(build_module, "PARALLEL_MIN_PAGES", 0)
    assert snapshot(parallel=True) == serial


def test_page_actions_and_markdown_copy(example: Path) -> None:
    toml = example / "dokk.toml"
    toml.write_text(
        toml.read_text(encoding="utf-8").replace(
            "https://example.com/", "https://example.com/repo/"
        ),
        encoding="utf-8",
    )
    out = build(example, search=False).out_dir
    md = (out / "guides/writing.md").read_text(encoding="utf-8")
    assert md.startswith("# Writing pages\n\nSee [installation](../getting-started/install.md)")
    html = (out / "guides/writing/index.html").read_text(encoding="utf-8")
    header = html[
        html.index('<header class="dk-page-header">') : html.index(
            "</header>", html.index("dk-page-header")
        )
    ]
    assert "<h1>Writing pages</h1>" in header
    assert 'data-dk-copy-page="/repo/guides/writing.md"' in header
    assert 'href="/repo/guides/writing.md"' in header  # View as Markdown
    assert (
        "https://claude.ai/new?q=Read%20from%20https%3A//example.com/repo/guides/writing/" in header
    )
    assert 'title="Previous: Nested page"' in header  # sidebar order
    assert 'disabled aria-label="Next"' in header  # last page


def test_no_ai_links_without_site_url(make_site) -> None:
    html = (build(make_site({"index.md": "# Home\n\nHi"})).out_dir / "index.html").read_text(
        encoding="utf-8"
    )
    assert "Open in Claude" not in html and "View as Markdown" in html


def test_themes_page_matches_vendored_colors() -> None:
    """docs/guides/themes.md lists every base and accent with its real values."""
    import json

    from dokk.themes import ACCENTS, BASES, code_styles

    page = (EXAMPLE.parents[1] / "docs" / "guides" / "themes" / "index.md").read_text(
        encoding="utf-8"
    )
    page = re.sub(r" *\| *", "|", page)  # mdformat pads table cells
    data = json.loads(
        (EXAMPLE.parents[1] / "src/dokk/data/shadcn-themes.json").read_text(encoding="utf-8")
    )
    for name in BASES:
        assert f":swatch[{data[name]['dark']['background']}]" in page, name
    for name in ACCENTS:
        light, dark = data[name]["light"]["primary"], data[name]["dark"]["primary"]
        code = "`{}` / `{}`".format(*code_styles(name))
        assert f"|`{name}`|:swatch[{light}]|:swatch[{dark}]|" in page, name
        assert code in page, name


def test_footer_credit_and_text(make_site) -> None:
    credit = '<p>Built with <a href="https://terminalkitten.github.io/dokk/">dokk</a></p>'
    out = build(make_site({"index.md": "Home"})).out_dir
    assert credit in (out / "index.html").read_text(encoding="utf-8")  # on by default
    assert credit in (out / "404.html").read_text(encoding="utf-8")

    toml = 'title = "T"\n[footer]\ntext = "© 2026 <Acme>"\ncredit = false\n'
    html = (build(make_site({"index.md": "Home"}, toml)).out_dir / "index.html").read_text(
        encoding="utf-8"
    )
    assert "<p>© 2026 &lt;Acme&gt;</p>" in html
    assert "Built with" not in html

    toml = 'title = "T"\n[footer]\ncredit = false\n'
    html = (build(make_site({"index.md": "Home"}, toml)).out_dir / "index.html").read_text(
        encoding="utf-8"
    )
    assert "dk-site-footer" not in html  # nothing to show, no empty footer


def test_custom_component_from_site_templates(make_site) -> None:
    root = make_site(
        {
            "index.md": (
                '::greet[Hello]{who="<you>"}\n\n'
                ":::greet[Twice]\nWith **body**.\n:::\n\n"
                "::::tabs\n:::tab[a]\nA\n:::\n::::\n"
            ),
            "img/x.png": "",
        }
    )
    components = root / "templates" / "components"
    components.mkdir(parents=True)
    template = '<p id="{{ id }}">{{ directive.title }}, {{ directive.attrs.get("who", "") }}</p>'
    (components / "greet.html.jinja").write_text(template + "{{ body }}", encoding="utf-8")
    html = (build(root).out_dir / "index.html").read_text(encoding="utf-8")
    assert '<p id="dk-greet-1">Hello, &lt;you&gt;</p>' in html  # attributes are escaped
    assert '<p id="dk-greet-2">Twice, </p><p>With <strong>body</strong>.</p>' in html
    assert 'id="dk-tabs-1"' in html  # built-in ids are unchanged

    (root / "docs" / "index.md").write_text("::nope\n", encoding="utf-8")
    with pytest.raises(DokkError, match="unknown directive ':::nope'"):
        build(root)


def test_markdown_in_page_titles(make_site) -> None:
    out = build(make_site({"index.md": "# Using `uv` & <x>\n\nBody\n"})).out_dir
    html = (out / "index.html").read_text(encoding="utf-8")
    assert "<h1>Using <code>uv</code> &amp; &lt;x&gt;</h1>" in html  # formatted, still escaped
    assert "<title>Using uv &amp; &lt;x&gt;</title>" in html  # plain text elsewhere
    assert "`" not in html.split("<h1>")[0]  # no backticks in <head> or the sidebar
    md = (out / "index.md").read_text(encoding="utf-8")
    assert md.startswith("# Using `uv` & <x>\n")  # the Markdown copy keeps the source


def test_verbose_logs_each_step_with_its_duration(example: Path, capsys) -> None:
    assert main(["build", "-v", "--root", str(example)]) == 0
    err = capsys.readouterr().err
    for name in ("config", "scan pages", "markdown (", "write pages", "built in"):
        assert name in err, name
    assert re.search(r"write pages: \d+ ms", err)
