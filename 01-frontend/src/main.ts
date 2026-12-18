import { bootstrapApplication } from '@angular/platform-browser';
import { appConfig } from './app/app.config';
import { App } from './app/app';

// Punto de entrada. Angular monta App en <app-root> y registra los proveedores de appConfig.
bootstrapApplication(App, appConfig)
  .catch((err) => console.error(err));
