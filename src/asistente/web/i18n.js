"use strict";

(function () {
  const { codigo, idiomas, textos } = JSON.parse(document.getElementById("catalogo-idioma").textContent);

  function t(clave, datos = {}) {
    return (textos[clave] ?? clave).replace(/\{(\w+)\}/g,
      (original, nombre) => Object.hasOwn(datos, nombre) ? datos[nombre] : original);
  }

  document.documentElement.lang = codigo;
  for (const elemento of document.querySelectorAll("[data-i18n]")) {
    elemento.textContent = t(elemento.dataset.i18n);
  }
  for (const atributo of ["title", "placeholder", "aria-label", "aria-description", "alt", "content"]) {
    const origen = `data-i18n-${atributo}`;
    for (const elemento of document.querySelectorAll(`[${origen}]`)) {
      elemento.setAttribute(atributo, t(elemento.getAttribute(origen)));
    }
  }
  const selector = document.getElementById("idioma");
  for (const [valor, nombre] of Object.entries(idiomas)) {
    const opcion = new Option(nombre, valor, false, codigo === valor);
    opcion.lang = valor;
    selector.add(opcion);
  }
  window.i18n = { codigo, t };
})();
