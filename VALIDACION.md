# Validación del paquete

Fecha: 26 de noviembre de 2026.

## Procesamiento y API

Resultado: **15 pruebas automáticas satisfactorias** con `python -m unittest discover -s tests -v`.

Se verificaron: agregación diaria UTC−5 con nueve bloques y ponderación de bordes; ocho bloques para día UTC; rechazo de bloques duplicados; conservación de huecos por cobertura insuficiente; lectura de HDF5 global sintético y publicación diaria; consulta del píxel fuente; conversión de porcentaje; formato COG; consulta HTTP y módulo de ejemplo; validación de parámetros; rutas privadas; teselas RGBA, escala y cambio de revisión de caché; extracción ZIP con rechazo de rutas externas.

## Navegador

Se ejecutó Chromium para verificar ATHENA en escritorio (1440 × 960), tableta (768 × 1024) y móviles de 390 × 844 y 320 × 740. Pasó la verificación opcional `python -m scripts.check_interface`, que utiliza datos temporales.

Se comprobaron la identidad ATHENA y sus logos, las tres secciones laterales, leyenda inicial 0–1, rechazo de valores fuera de rango, bloqueo cuando mínimo ≥ máximo, cambio de paleta, conservación del tema al recargar y navegar a «Acerca de», consulta con popup `0.322 m³/m³`, incorporación de una nueva fecha mediante el importador, actualización del catálogo, fechas separadas por producto y activación de una capa hidrográfica temporal desde el control del mapa. Se verificó la ausencia de desbordamiento horizontal en los tres tamaños reducidos. No se registraron errores JavaScript.

La prueba sustituye las teselas externas por imágenes transparentes para no depender de la red del proveedor. Por separado se verificó una respuesta HTTP 200 de teselas de CARTO claro y oscuro, Esri World Imagery y NASA GIBS Blue Marble. Esto comprueba acceso en el momento de revisión, no garantiza su disponibilidad futura ni sustituye una prueba de carga.

## Alcance pendiente

- Autenticación y descarga de observaciones reales con la cuenta Earthdata del usuario.
- Conexión al FTP/FTPS y cartografía institucional del usuario.
- Instalación y tareas programadas en el Windows o servidor de destino.
- Pruebas de capacidad, continuidad y publicación pública con HTTPS.
- Revisión científica y cartográfica institucional para operación.

Las pruebas HDF5 utilizan fixtures y no sustituyen una comprobación con granulados reales. El servidor se entrega como una base funcional para desarrollo y piloto; los ejemplos de despliegue requieren adaptar rutas, dominio y entorno.
