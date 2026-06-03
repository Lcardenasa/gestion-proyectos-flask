
# Gestión de Proyectos - Versión Limpia 9.00

Módulos incluidos:
1. Registro de Proyecto
2. Cronograma
3. Presupuesto

Se eliminaron los módulos de guía:
- Tareas
- Usuarios
- Documentos
- Fases independientes
- Hoja de horas
- Problemas
- Rentabilidad fija
- Vista Admin
- Mis Proyectos

Ejecución:

python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py

Abrir:
http://127.0.0.1:5000


# Versión 9.01 - Tipo de Proyecto

Cambio:
- Se agrega campo Tipo de Proyecto al registro.
- Opciones:
  - Compra/Venta
  - Proyecto
  - Proyecto + Soporte
  - Soporte
  - Alquiler
  - Consultoría
  - Migración
- Se muestra en la tabla principal de Gestión de Proyectos.


# Versión 9.02 - Documentos OneDrive

Nuevo módulo:
- Documentos

Funcionalidad:
- Asociar enlaces OneDrive por proyecto/OP.
- Registrar categoría: Contrato, Cotización, Factura, Acta, Entregable, Cronograma, Presupuesto, Evidencia, Otro.
- Guardar nombre, fecha, usuario, descripción y enlace.
- Abrir documento en nueva pestaña.
- Eliminar documento asociado.
- Filtrar por proyecto y buscar documentos.


# Versión 9.03 - Cronograma con subtareas editables

Cambios:
- Solo se pueden editar las subtareas.
- Las tareas superiores/resumen se bloquean.
- Las tareas superiores calculan automáticamente su avance.
- Si el Excel no trae nivel de esquema, se detectan fases/resumen por texto:
  INICIO, PLANIFICACIÓN, REQUERIMIENTOS, EJECUCIÓN, CIERRE, etc.


# Versión 9.04 - Documentos por etapa

Cambios:
- El módulo Documentos se divide visualmente en:
  - Concepción
  - Ejecución
  - Cierre
- Para visualizar documentos se selecciona primero una OP.
- Cada documento se asocia a etapa, categoría y enlace OneDrive.


# Versión 9.06 - Menú corregido

Estructura final del menú:
- PRINCIPAL
  - Gestión de Proyectos
- PLANEAMIENTO
  - Cronograma
  - Documentos
- SEGUIMIENTO
  - Presupuesto

Se eliminó la duplicidad de Seguimiento y Presupuesto.


# Versión 9.07 - Rentabilidad

Cambios:
- Se agrega cálculo de rentabilidad en el modal Costos.
- Fórmula: Rentabilidad = Precio sin IGV - Costo Real.
- Fórmula margen: Rentabilidad / Precio sin IGV * 100.
- Se agrega KPI de Precio sin IGV.


# Versión 9.08 - Búsqueda de cronogramas

Cambio:
- Se agrega buscador en el módulo Cronograma.
- Permite buscar por OP, nombre del cronograma, proyecto o cliente.
- Se conserva como base la versión v9.07 con rentabilidad.


Versión 9.09
- Corrección visual de fechas del cronograma.


# Versión 9.10 - Presupuesto editable

Cambios:
- Se puede agregar nueva partida manual.
- Se puede editar item, categoría, descripción, proveedor, OC, cantidad, costo estimado y costo real.
- Se puede eliminar partidas.
- Se recalcula costo total automáticamente.
- El ahorro se actualiza según estimado - real.


# Versión 9.11 - Presupuesto agrupado por partida

Cambios:
- El presupuesto se ordena por partida/categoría principal.
- La partida principal muestra la suma automática de sus subpartidas.
- Cada subpartida carga sus costos a la categoría correspondiente.
- Botón + en cada categoría para agregar subpartida dentro de esa partida.
- Al editar costo estimado o real, se recalcula el total del grupo.


# Versión 9.12 - Cronograma Item 1 automático

Corrección:
- La actividad principal Item 1 ahora calcula su avance usando todas las subtareas reales del cronograma.
- Las fases intermedias mantienen el cálculo por bloque.
- Las subtareas siguen siendo las únicas editables.


# Versión 9.14 - KPIs y filtro por Quarter/Año

Cambios:
- Se agregan KPIs:
  - Proyectos rentables
  - En ejecución
  - Proyectos cerrados
  - Proyecto más rentable
- Se agrega filtro por Quarter:
  - Q1 Enero-Marzo
  - Q2 Abril-Junio
  - Q3 Julio-Septiembre
  - Q4 Octubre-Diciembre
- Se agrega filtro por año según fecha de asignación.


# Versión 9.15 - Duplicar presupuesto

Cambios:
- Se agrega botón “Duplicar Presupuesto”.
- Duplica el presupuesto seleccionado con sus categorías, subpartidas, costos, OC, proveedor y estructura.
- Permite crear un nuevo presupuesto desde cero usando el mismo formato editable existente.


# Versión 9.16 - Editar proyecto

Cambios:
- Se agrega botón Editar en la tabla de proyectos.
- Permite modificar OP, nombre, cliente, RUC, comercial, tipo cliente, tipo proyecto, moneda, costo estimado, precio sin IGV, fecha de asignación, contacto y descripción.
- Se actualiza la vista principal automáticamente.


# Versión 9.17 - Duplicar presupuesto con OP destino

Cambios:
- Al duplicar presupuesto ahora permite seleccionar la OP / Proyecto destino.
- Copia categorías, subpartidas, costos, proveedor, OC y estructura al proyecto seleccionado.
- Recalcula el costo total de la OP destino.


# Versión 9.18 - Cronograma editable

Cambios:
- Se pueden editar actividades y subactividades.
- Campos editables: item, actividad, responsable, fecha inicio, fecha fin, avance y dependencias.
- Las actividades superiores mantienen avance calculado automáticamente.
- Se puede agregar nueva actividad/subactividad manualmente.
- Se puede eliminar actividades.


# Versión 9.19 - Documentos con Planeamiento

Cambios:
- Se agrega etapa Planeamiento en Documentos.
- Vista Documentos queda dividida en:
  - Concepción
  - Planeamiento
  - Ejecución
  - Cierre
- KPI de documentos incluye Planeamiento.
