import { test } from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
// Prueba estática del proxy de desarrollo. El flujo HTTP completo se prueba en soporte/integracion.py.
const routes=JSON.parse(readFileSync('proxy.conf.json'));
test('Angular separa entrenamiento y consulta',()=>{
  assert.equal(routes['/train'].target,'http://127.0.0.1:8411');
  for(const path of ['/runs','/runs/**','/predict']){
    assert.equal(routes[path].target,'http://127.0.0.1:8412');
  }
});
