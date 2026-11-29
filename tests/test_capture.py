"""respx-mocked tests for rankguard.snapshot.capture. No real network access."""

import httpx
import respx

from rankguard.snapshot.capture import (
    capture_page,
    capture_site,
    fetch_robots_txt,
    fetch_sitemap_paths,
)

BASE = "http://localhost:3000"
KNOWN_HOSTS = {"localhost:3000", "fixture.rankguard.dev"}

HOME_HTML = """
<html><head><title>Home</title></head>
<body><h1>Home</h1>
<a href="/about">About</a>
<a href="/products">Products</a>
<a href="https://external.example/">External</a>
</body></html>
"""

ABOUT_HTML = """
<html><head><title>About</title></head>
<body><h1>About</h1><a href="/">Home</a></body></html>
"""

PRODUCTS_HTML = """
<html><head><title>Products</title></head>
<body><h1>Products</h1><a href="/">Home</a></body></html>
"""

SITEMAP_XML = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://fixture.rankguard.dev/</loc></url>
<url><loc>https://fixture.rankguard.dev/about</loc></url>
<url><loc>https://fixture.rankguard.dev/products</loc></url>
<url><loc>https://fixture.rankguard.dev/hidden</loc></url>
</urlset>
"""

ROBOTS_TXT = "User-Agent: *\nAllow: /\nSitemap: https://fixture.rankguard.dev/sitemap.xml\n"


@respx.mock
async def test_capture_page_follows_redirect_chain():
    respx.get(f"{BASE}/old-products").mock(
        return_value=httpx.Response(308, headers={"location": "/products"})
    )
    respx.get(f"{BASE}/products").mock(return_value=httpx.Response(200, html=PRODUCTS_HTML))

    async with httpx.AsyncClient() as client:
        page = await capture_page(client, f"{BASE}/old-products", KNOWN_HOSTS)

    assert page.status_code == 308
    assert page.redirect_chain == [(308, f"{BASE}/products")]
    assert page.final_url == f"{BASE}/products"
    assert page.title == "Products"


@respx.mock
async def test_capture_page_no_redirect():
    respx.get(f"{BASE}/about").mock(return_value=httpx.Response(200, html=ABOUT_HTML))

    async with httpx.AsyncClient() as client:
        page = await capture_page(client, f"{BASE}/about", KNOWN_HOSTS)

    assert page.status_code == 200
    assert page.redirect_chain == []
    assert page.final_url is None
    assert page.title == "About"


@respx.mock
async def test_fetch_robots_txt():
    respx.get(f"{BASE}/robots.txt").mock(return_value=httpx.Response(200, text=ROBOTS_TXT))

    async with httpx.AsyncClient() as client:
        text = await fetch_robots_txt(client, BASE)

    assert text == ROBOTS_TXT


@respx.mock
async def test_fetch_robots_txt_missing():
    respx.get(f"{BASE}/robots.txt").mock(return_value=httpx.Response(404))

    async with httpx.AsyncClient() as client:
        text = await fetch_robots_txt(client, BASE)

    assert text is None


@respx.mock
async def test_fetch_sitemap_paths():
    respx.get(f"{BASE}/sitemap.xml").mock(return_value=httpx.Response(200, text=SITEMAP_XML))

    async with httpx.AsyncClient() as client:
        paths = await fetch_sitemap_paths(client, BASE, KNOWN_HOSTS)

    assert paths == {"/", "/about", "/products", "/hidden"}


@respx.mock
async def test_capture_site_crawls_and_unions_sitemap():
    respx.get(f"{BASE}/robots.txt").mock(return_value=httpx.Response(200, text=ROBOTS_TXT))
    respx.get(f"{BASE}/sitemap.xml").mock(return_value=httpx.Response(200, text=SITEMAP_XML))
    respx.get(f"{BASE}/").mock(return_value=httpx.Response(200, html=HOME_HTML))
    respx.get(f"{BASE}/about").mock(return_value=httpx.Response(200, html=ABOUT_HTML))
    respx.get(f"{BASE}/products").mock(return_value=httpx.Response(200, html=PRODUCTS_HTML))
    # only reachable via the sitemap, not linked from any crawled page
    respx.get(f"{BASE}/hidden").mock(return_value=httpx.Response(200, html=ABOUT_HTML))

    site = await capture_site(BASE, known_hosts=KNOWN_HOSTS, concurrency=4)

    assert site.robots_txt == ROBOTS_TXT
    assert site.sitemap_paths == ["/", "/about", "/hidden", "/products"]
    assert set(site.pages) == {"/", "/about", "/products", "/hidden"}
    assert site.pages["/"].title == "Home"
    # external link must not show up as an internal link or get crawled
    assert "https://external.example/" not in site.pages["/"].internal_links
