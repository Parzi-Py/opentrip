# Manual: Sistema de Puntos de Lealtad y Referidos

Este manual explica de forma sencilla cómo funcionan los **Puntos de Lealtad**, los **Niveles de Cliente** y el **Motor de Referidos (Descuentos y Saldo a Favor)** en **OpenTrip ERP**.

---

## 1. Sistema de Puntos de Lealtad

Cada cliente acumula puntos automáticamente cuando realiza reservas o recomienda nuevos viajeros.

### ¿Cómo se ganan puntos?
1. **Por compras propias:** Se acredita **1 punto por cada `$1,000` MXN** en costo de habitación (`costo_habitacion / 1000`, redondeado hacia abajo).
2. **Bono por referidos:** Cada vez que un cliente recomienda una habitación válida (seleccionándolo en el campo **Referente** al crear la reserva), el promotor recibe **`+10 puntos`** adicionales.
3. **Ajustes manuales (Admin):** Un Administrador puede otorgar bonos o registrar canjes desde el expediente del cliente en **Clientes y Reservas**.

> [!NOTE]
> El sistema no permite **autorreferidos**: el cliente titular y el referente deben ser personas distintas.

### Niveles de Lealtad
El nivel del cliente se calcula automáticamente con base en su acumulado histórico de puntos (`puntos_historicos`):

| Nivel | Puntos Históricos |
| :--- | :---: |
| **Bronce** | `0` – `60` pts |
| **Plata** | `61` – `130` pts |
| **Oro** | `131` – `320` pts |
| **Platino** | `321` – `700` pts |
| **Diamante** | Más de `700` pts |

---

## 2. Sistema de Referidos (2 Modalidades)

Cuando creas una habitación o reserva e indicas un **Cliente Referente**, **OpenTrip ERP** aplica automáticamente una de estas dos modalidades:

### Modalidad A: Descuento Interno en Grupo (Organizador que viaja)
Aplica cuando el referente **también tiene una habitación reservada dentro del mismo grupo**.
- El descuento se calcula sobre la tarifa neta de **1 persona adulta** (descontando transporte) según cuántas habitaciones haya referido dentro del grupo:

| Habitaciones Referidas | Descuento sobre 1 Adulto Neto |
| :---: | :---: |
| `3` a `5` habitaciones | **15%** |
| `6` a `10` habitaciones | **50%** |
| `11` a `14` habitaciones | **75%** |
| `15` o más habitaciones | **100%** |

- El descuento se aplica directamente a la habitación del referente.
- Si el cliente ya había pagado de más y su saldo queda negativo al aplicar el descuento, el excedente se transfiere automáticamente a su **Monedero (Saldo a Favor)**.

### Modalidad B: Monedero de Saldo a Favor (Promotor externo o Individual)
Aplica en **reservas individuales** o cuando el referente **no viaja dentro del grupo**.
- El promotor gana una comisión en dinero real acreditada a su **Saldo a Favor**, calculada por tramos según el volumen que haya referido en los **últimos 365 días**:

| Tramo (Volumen en últimos 365 días) | Nivel Referidor | Comisión |
| :--- | :---: | :---: |
| `$0` a `$50,000` | Socio Plata (Inicial) | **2.00%** |
| `$50,000.01` a `$200,000` | Socio Oro | **2.75%** |
| Más de `$200,000` | Socio Platino | **3.50%** |

---

## 3. ¿Cómo usar el Saldo a Favor (Monedero) en un pago?
1. Ve a **`☰ MENÚ` → `Finanzas y Recibos`** y haz clic en registrar un nuevo ingreso/abono.
2. En **Forma de Pago**, selecciona **`Saldo a Favor`**.
3. El sistema descontará el monto del monedero del cliente pagador.
   - **Regla de tope:** El uso de Saldo a Favor tiene un límite máximo del **80%** del costo total de la reserva para proteger el flujo de caja operativo.
