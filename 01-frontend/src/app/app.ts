import { Component, inject, signal } from "@angular/core";
import { HttpClient } from "@angular/common/http";
import { FormsModule, NgForm } from "@angular/forms";

// Las cuatro medidas se expresan en centímetros. El backend decide el orden del vector.
const example = {
  sepal_length: 5.9,
  sepal_width: 3.0,
  petal_length: 4.2,
  petal_width: 1.5,
};
// Vista parcial del manifiesto publicado. El CSV incluye otras métricas y tiempos.
type Run = {
  run: string;
  winner: string;
  rows: { model: string; stage: string; f1: number; accuracy: number }[];
};
type Sample = typeof example;

/**
 * Extrae una especie legible de las respuestas compatibles con la interfaz original.
 * Iris Lab devuelve class_name y utiliza únicamente versicolor y virginica.
 * Devuelve null si el servicio responde sin una etiqueta reconocible.
 */
export function species(response: unknown): string | null {
  if (Array.isArray(response)) return species(response[0]);
  if (response && typeof response === "object") {
    const data = response as Record<string, unknown>;
    for (const key of [
      "species",
      "predicted_species",
      "class_name",
      "target_name",
      "especie",
      "label",
      "prediction",
      "prediccion",
      "predicted_class",
      "class",
      "result",
      "predictions",
      "data",
    ]) {
      const value = species(data[key]);
      if (value) return value;
    }
  }
  if (typeof response !== "string") return null;
  const name = String(response)
    .trim()
    .toLowerCase()
    .replace(/^iris[ _-]*/, "");
  const names = ["setosa", "versicolor", "virginica"];
  const match = names.find((n) => n === name);
  return match ? "Iris " + match : null;
}

/** Coordina las dos APIs usando rutas relativas al dominio de la aplicación. */
@Component({
  selector: "app-root",
  imports: [FormsModule],
  templateUrl: "./app.html",
  styleUrl: "./app.css",
})
export class App {
  // El proxy de Angular decide el puerto local. En AWS CloudFront y el ALB eligen el destino.
  private http = inject(HttpClient);
  runs = signal<string[]>([]);
  current = signal<Run | null>(null);
  model = signal("");
  // pending bloquea cambios de versión. loading señala una predicción en curso.
  pending = signal(false);
  notice = signal("");
  worker = signal("");

  /** Consultar el catálogo al abrir la página permite recuperar entrenamientos anteriores. */
  constructor() {
    this.refresh();
  }
  /** Selecciona la primera ejecución publicada o invita a entrenar si el catálogo está vacío. */
  refresh() {
    this.pending.set(true);
    this.notice.set("");
    this.http.get<string[]>("/runs").subscribe({
      next: (ids) => {
        this.runs.set(ids);
        if (ids.length) this.selectRun(ids[0]);
        else {
          this.pending.set(false);
          this.notice.set("Entrena los modelos para comenzar.");
        }
      },
      error: () => this.failed(),
    });
  }
  /** Carga el manifiesto del identificador elegido sin descargar los archivos joblib. */
  selectRun(id: string) {
    this.pending.set(true);
    this.http
      .get<Run>("/runs/" + id)
      .subscribe({ next: (r) => this.show(r), error: () => this.failed() });
  }
  /** Activa la copia final del ganador y limpia resultados de la selección anterior. */
  show(r: Run) {
    this.clear();
    this.current.set(r);
    this.model.set("Final - " + r.winner);
    this.pending.set(false);
    this.notice.set("");
  }
  /** Un 409 al entrenar indica que otra petición ya ocupa el proceso. */
  failed(code = 0) {
    this.pending.set(false);
    this.notice.set(
      code === 409
        ? "Hay un entrenamiento en curso. Actualiza en unos segundos."
        : "No se pudo completar la operación. Actualiza para volver a consultar.",
    );
  }
  /**
   * Solicita un entrenamiento síncrono y muestra el manifiesto devuelto por la API.
   * El cliente espera 110 s. En AWS el origen puede agotar su espera a los 60 s.
   * Conviene actualizar el catálogo antes de repetir una solicitud interrumpida.
   */
  train() {
    this.pending.set(true);
    this.notice.set("Entrenando 11 modelos en secuencia…");
    this.http.post<Run>("/train", {}, { timeout: 110000 }).subscribe({
      next: (r) => {
        this.runs.update((ids) => [r.run, ...ids]);
        this.show(r);
      },
      error: (e) => this.failed(e.status),
    });
  }
  // Cada clave del formulario coincide con un campo de IrisInput en predicción.
  readonly groups = [
    { name: "Sépalo", fields: ["sepal_length", "sepal_width"] },
    { name: "Pétalo", fields: ["petal_length", "petal_width"] },
  ] as const;
  sample = { ...example };
  loading = signal(false);
  result = signal("");
  error = signal("");
  history = signal<{ sample: Sample; name: string; detail: string }[]>([]);

  /** Descarta la respuesta anterior pero conserva las medidas y el historial. */
  clear() {
    this.worker.set("");
    this.result.set("");
    this.error.set("");
  }
  /** Restaura el ejemplo inicial o recupera las medidas de una consulta anterior. */
  reset(form: NgForm, sample = example) {
    form.resetForm({ ...sample });
    this.clear();
  }
  /**
   * Envía medidas válidas, versión y modelo a /predict. El historial guarda las últimas
   * 20 consultas satisfactorias de esta sesión junto al proceso que respondió.
   */
  predict(form: NgForm) {
    if (this.loading() || !this.current() || !form.valid) return;
    // Capturar una copia evita que cambios posteriores del formulario alteren el historial.
    const sample = { ...this.sample };
    this.clear();
    this.loading.set(true);
    const model = this.model(),
      run = this.current()!.run;
    this.http
      .post<{ worker: string }>(
        "/predict",
        { ...sample, run, model },
        { timeout: 15000 },
      )
      .subscribe({
        next: (response) => {
          this.loading.set(false);
          const name = species(response);
          if (!name) {
            this.error.set(
              "El modelo devolvió una respuesta sin una especie reconocible.",
            );
            return;
          }
          this.result.set(name);
          this.worker.set(response.worker);
          this.history.update((rows) =>
            [
              {
                sample,
                name,
                detail: model + " · " + run + " · " + response.worker,
              },
              ...rows,
            ].slice(0, 20),
          );
        },
        error: (err) => {
          this.loading.set(false);
          this.error.set(
            [400, 422].includes(err.status)
              ? "El servicio rechazó las medidas. Revisa los valores."
              : "No se pudo obtener la predicción. Vuelve a intentarlo en unos segundos.",
          );
        },
      });
  }
}
