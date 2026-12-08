// Vista Transcripción (Fase 6): buscar lo que se dice en todo el material y el glosario de nombres propios.
"use strict";

(function () {
  const { $, api, mostrarAviso, ocultarAviso, formatoNumero } = window.comun;

  function celda(texto) {
    const td = document.createElement("td");
    td.textContent = texto;
    return td;
  }

  async function entrar(proyecto) {
    ocultarAviso();
    $("voz-titulo").textContent = proyecto ? `Transcripción de «${proyecto.nombre}»` : "Transcripción";
    $("buscar-estado").textContent = "";
    $("glosario-estado").textContent = "";
    $("buscar-tabla").hidden = true;
    const r = await api("GET", "/api/proyectos/glosario");
    if (!r.ok) {
      mostrarAviso((r.datos && r.datos.mensaje) || "No he podido leer el glosario.", (r.datos && r.datos.detalle) || "");
      return;
    }
    $("glosario-texto").value = r.datos.texto;
    $("voz-datos").textContent = r.datos.transcritos
      ? `${formatoNumero.format(r.datos.transcritos)} clips transcritos.`
      : "Todavía no hay nada transcrito: enciende «Transcribir» en Preparar y pulsa Empezar.";
  }

  async function buscar(evento) {
    evento.preventDefault();
    const texto = $("buscar-texto").value.trim();
    if (!texto) {
      $("buscar-estado").textContent = "Escribe una palabra o frase para buscar.";
      $("buscar-texto").focus();
      return;
    }
    const r = await api("GET", `/api/proyectos/buscar?q=${encodeURIComponent(texto)}`);
    if (!r.ok) {
      mostrarAviso((r.datos && r.datos.mensaje) || "No he podido buscar.", (r.datos && r.datos.detalle) || "");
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
    $("buscar-estado").textContent = r.datos.length === 0 ? `No se dice «${texto}» en ningún clip.`
      : r.datos.length === 1 ? `Se dice 1 vez.` : r.datos.length >= 500 ? "Se dice 500 veces o más: afina la búsqueda."
        : `Se dice ${formatoNumero.format(r.datos.length)} veces.`;
  }

  async function guardarGlosario(evento) {
    evento.preventDefault();
    const boton = $("glosario-guardar");
    boton.disabled = true;
    try {
      const r = await api("POST", "/api/proyectos/glosario", { texto: $("glosario-texto").value });
      if (!r.ok) {
        mostrarAviso((r.datos && r.datos.mensaje) || "No he podido guardar el glosario.", (r.datos && r.datos.detalle) || "");
        return;
      }
      const d = r.datos;
      $("glosario-texto").value = d.glosario.join("\n");
      const partes = [`Glosario guardado (${formatoNumero.format(d.glosario.length)} términos).`];
      if (d.corregidas) partes.push(`${formatoNumero.format(d.corregidas)} palabras corregidas.`);
      if (d.deshechas) partes.push(`${formatoNumero.format(d.deshechas)} correcciones deshechas.`);
      if (d.por_repasar) partes.push(`${formatoNumero.format(d.por_repasar)} clips se repasarán con la voz en la próxima preparación.`);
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
