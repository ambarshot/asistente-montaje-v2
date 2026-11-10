---
name: accesibilidad
description: Reglas de interfaz accesible y comprensible para usuarios no técnicos — teclado completo, foco visible, lectores de pantalla (nombres accesibles, aria-live), contraste con tokens de Hallmark, mensajes de error en lenguaje sencillo, tareas largas con progreso y cancelación, y cómo probarlo con webapp-testing. Úsala siempre que se diseñe, programe, revise o pruebe cualquier pantalla, botón, formulario, aviso, diálogo, barra de progreso o mensaje de error de la app, aunque nadie diga "accesibilidad".
---

# Interfaz accesible y clara

El usuario final es un montador, no un informático, y la app maneja horas de trabajo
ajeno. Una interfaz clara evita errores caros; una accesible funciona además con
teclado y lector de pantalla. La v1 no hizo **nada** de accesibilidad (ni nombres
accesibles, ni atajos, ni orden de tabulación, color de acento fijo en el código):
en la v2 se hace desde la primera pantalla, no al final.

Esta skill complementa a Hallmark (diseño) y webapp-testing (pruebas).

## Teclado
- Todo se puede hacer sin ratón: Tab/Mayús+Tab en orden lógico, Enter/Espacio
  activan, Esc cierra diálogos y cancela, flechas en listas y pestañas.
- Foco **siempre visible** (anillo con token de Hallmark, nunca `outline: none`).
- Al abrir un diálogo, el foco va dentro y queda atrapado; al cerrarlo, vuelve al
  botón que lo abrió.
- Arrastrar y soltar carpetas siempre tiene alternativa con botón "Elegir carpeta…".
- Doble clic nunca es la única forma de abrir algo (la v1 tuvo un bug con el doble
  clic en "Proyectos recientes"): Enter y un botón visible también abren.

## Lectores de pantalla
- Elementos nativos (`<button>`, `<label for>`, `<input>`) antes que `div` con eventos.
- Todo control tiene nombre accesible; los botones de solo icono llevan `aria-label`.
- Progreso y avisos en una región `aria-live="polite"` (errores graves: `assertive`).
- Las tablas de resultados usan `<table>` con cabeceras reales.
- Un `<h1>` por pantalla y encabezados en orden.

## Visual
- Colores, tamaños y espacios solo con tokens de Hallmark. Contraste mínimo 4,5:1 en
  texto y 3:1 en bordes de controles y foco.
- Nunca solo color para comunicar estado: icono + texto ("✓ Verificado",
  "⚠ Fecha sospechosa").
- Respetar `prefers-reduced-motion` y que todo funcione con el texto al 200 %.

## Mensajes para el usuario
Formato de cada aviso o error:
1. **Qué ha pasado**, en una frase sin jerga ("3 archivos no se han podido copiar").
2. **Qué puede hacer** (botón de acción si se puede: "Reintentar", "Ver informe",
   "Cambiar el proyecto a los fps del material").
3. **Detalle técnico** plegado ("Ver detalles"), para soporte.
Nunca "Error 0x80070005" a secas. Si la hoja Excel está abierta, se dice "Cierra el
Excel y pulsa Reintentar" en vez de crear "_2" **(v1)**. Ante un fallo inesperado,
se guarda en el log y se dice "La app sigue funcionando" **(v1)**.
Opciones técnicas: plegadas en "Opciones avanzadas", con una ayuda "?" que explica
en una línea.

## Tareas largas
Nunca congelan la interfaz: corren en segundo plano con barra de progreso (con texto:
"Copiando 12 de 340"), tiempo estimado si es fiable, y botón **Cancelar** que deja
todo limpio. Al terminar: resumen + enlace al informe.

## Cómo probar (en cada fase con interfaz)
- `hallmark audit` sobre las pantallas tocadas.
- Con webapp-testing (Playwright):
  - Recorrer la pantalla solo con `keyboard.press("Tab")` y comprobar que cada
    control recibe foco en orden y se activa con Enter/Espacio.
  - Comprobar nombres accesibles con `get_by_role(..., name=...)`: si un test no
    encuentra un botón por rol y nombre, un lector de pantalla tampoco.
  - Comprobar que Esc cierra diálogos y el foco vuelve.
  - Simular un error y verificar el texto del mensaje y la región `aria-live`.
- Las pruebas de interfaz se apoyan en lógica separada: la lógica se testea sin
  interfaz (en la v1, arrancar la ventana real en todos los tests de interfaz los
  hizo frágiles).
