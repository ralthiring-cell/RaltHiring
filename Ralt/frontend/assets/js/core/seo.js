/**
 * SEO helper: sets canonical link, Open Graph, Twitter Card tags & BreadcrumbList JSON-LD.
 */
export function applySeoMeta({
  title,
  description = "Find verified jobs across India on RALT Hiring.",
  canonicalUrl = window.location.href.split("#")[0],
  breadcrumbs = [],
} = {}) {
  if (title) document.title = title;

  const setMeta = (attr, key, content) => {
    if (!content) return;
    let tag = document.querySelector(`meta[${attr}="${key}"]`);
    if (!tag) {
      tag = document.createElement("meta");
      tag.setAttribute(attr, key);
      document.head.appendChild(tag);
    }
    tag.setAttribute("content", content);
  };

  setMeta("name", "description", description);
  setMeta("property", "og:title", title || document.title);
  setMeta("property", "og:description", description);
  setMeta("property", "og:type", "website");
  setMeta("property", "og:url", canonicalUrl);
  setMeta("name", "twitter:card", "summary_large_image");
  setMeta("name", "twitter:title", title || document.title);
  setMeta("name", "twitter:description", description);

  let link = document.querySelector('link[rel="canonical"]');
  if (!link) {
    link = document.createElement("link");
    link.setAttribute("rel", "canonical");
    document.head.appendChild(link);
  }
  link.setAttribute("href", canonicalUrl);

  if (breadcrumbs.length) {
    const existing = document.getElementById("ralt-breadcrumb-ld");
    if (existing) existing.remove();
    const script = document.createElement("script");
    script.id = "ralt-breadcrumb-ld";
    script.type = "application/ld+json";
    script.textContent = JSON.stringify({
      "@context": "https://schema.org",
      "@type": "BreadcrumbList",
      itemListElement: breadcrumbs.map((b, idx) => ({
        "@type": "ListItem",
        position: idx + 1,
        name: b.name,
        item: b.url,
      })),
    });
    document.head.appendChild(script);
  }
}
