() => [...document.querySelectorAll("a,button,input,select,textarea,[role=button],[role=option],[role=switch],[role=tab]")]
  .filter(e => e.offsetParent !== null)
  .map(e => [
      e.tagName,
      (e.getAttribute("aria-label") || e.innerText || e.value || "").trim().replace(/\s+/g, " ").slice(0, 70),
      e.getAttribute("href"),
      e.className.toString().slice(0, 50),
      Math.round(e.getBoundingClientRect().width) + "x" + Math.round(e.getBoundingClientRect().height)
  ])
