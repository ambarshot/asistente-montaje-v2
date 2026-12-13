// Vista Transcripción (Fase 6): buscar lo que se dice en todo el material y el glosario de nombres propios.
"use strict";

(function () {
  const { t } = window.i18n;
  const { $, api, mostrarAviso, ocultarAviso, formatoNumero } = window.comun;

  function celda(texto) {
    const td = document.createElement("td");
    td.textContent = texto;
    return td;
  }

  async function entrar(proyecto) {
    ocultarAviso();
    $("voz-titulo").textContent = proyecto ? t("web.voz.transcripcion-proyecto", { nombre: proyecto.nombre }) : t("web.html.transcripcion");
    $("buscar-estado").textContent = "";
    $("glosario-estado").textContent = "";
    $("buscar-tabla").hidden = true;
    const r = await api("GET", "/api/proyectos/glosario");
    if (!r.ok) {
      mostrarAviso((r.datos && r.datos.mensaje) || t("web.voz.glosario-no-leido"), (r.datos && r.datos.detalle) || "");
      return;
    }
    $("glosario-texto").value = r.datos.texto;
    $("voz-datos").textContent = r.datos.transcritos
      ? t("web.voz.clips-transcritos", { valor: formatoNumero.format(r.datos.transcritos) })
      : t("web.voz.nada-transcrito");
  }

  async function buscar(evento) {
    evento.preventDefault();
    const texto = $("buscar-texto").value.trim();
    if (!texto) {
      $("buscar-estado").textContent = t("web.voz.falta-busqueda");
      $("buscar-texto").focus();
      return;
    }
    const r = await api("GET", `/api/proyectos/buscar?q=${encodeURIComponent(texto)}`);
    if (!r.ok) {
      mostrarAviso((r.datos && r.datos.mensaje) || t("web.voz.busqueda-fallida"), (r.datos && r.datos.detalle) || "");
      return;
    }
    $("buscar-filas").replaceChildren(...r.datos.map((c) => {
      const tr = document.createElement("tr");
      const tc = celda(c.tc);
      tc.className = "num";
      tr.append(celda(c.clip), tc, celda(c.frase));
      return tr;
    }));
    $("buscar-tabla").hidden = r.datos.length === 0;
    $("buscar-estado").textContent = r.datos.length === 0 ? t("web.voz.sin-resultados", { texto })
      : r.datos.length === 1 ? t("web.voz.un-resultado") : r.datos.length >= 500 ? t("web.voz.muchos-resultados")
        : t("web.voz.resultados", { valor: formatoNumero.format(r.datos.length) });
  }

  async function guardarGlosario(evento) {
    evento.preventDefault();
    const boton = $("glosario-guardar");
    boton.disabled = true;
    try {
      const r = await api("POST", "/api/proyectos/glosario", { texto: $("glosario-texto").value });
      if (!r.ok) {
        mostrarAviso((r.datos && r.datos.mensaje) || t("web.voz.glosario-no-guardado"), (r.datos && r.datos.detalle) || "");
        return;
      }
      const d = r.datos;
      $("glosario-texto").value = d.glosario.join("\n");
      const partes = [t("web.voz.glosario-guardado", { valor: formatoNumero.format(d.glosario.length) })];
      if (d.corregidas) partes.push(t("web.voz.palabras-corregidas", { valor: formatoNumero.format(d.corregidas) }));
      if (d.deshechas) partes.push(t("web.voz.correcciones-deshacidas", { valor: formatoNumero.format(d.deshechas) }));
      if (d.por_repasar) partes.push(t("web.voz.clips-pendientes", { valor: formatoNumero.format(d.por_repasar) }));
      if (d.aviso) partes.push(d.aviso);
      $("glosario-estado").textContent = partes.join(" ");
    } finally {
      boton.disabled = false;
    }
  }

  $("form-buscar").addEventListener("submit", buscar);
  $("form-glosario").addEventListener("submit", guardarGlosario);
  window.voz = { entrar };
})();
