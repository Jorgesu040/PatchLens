import { afterEach, test } from 'node:test'
import assert from 'node:assert/strict'

import { request } from '../src/api/client.js'

const realFetch = globalThis.fetch
afterEach(() => { globalThis.fetch = realFetch })

/** Sustituye fetch, guarda la última llamada y devuelve la respuesta indicada. */
function mockFetch(response) {
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options })
    return { ok: true, status: 200, json: async () => ({}), ...response }
  }
  return calls
}

test('GET usa el prefijo /api y devuelve el JSON', async () => {
  const calls = mockFetch({ json: async () => [{ id: 'demo' }] })
  assert.deepEqual(await request('/analyses'), [{ id: 'demo' }])
  assert.equal(calls[0].url, '/api/analyses')
  assert.equal(calls[0].options.method, 'GET')
})

test('un objeto se envía como JSON con su cabecera', async () => {
  const calls = mockFetch()
  await request('/analyses/demo/chat', { method: 'POST', body: { message: 'hola' } })
  assert.equal(calls[0].options.headers['Content-Type'], 'application/json')
  assert.equal(calls[0].options.body, '{"message":"hola"}')
})

test('FormData se envía sin serializar ni Content-Type manual', async () => {
  const calls = mockFetch()
  const form = new FormData()
  form.append('engines', 'SimpleDiff')
  await request('/analyses', { method: 'POST', body: form })
  assert.equal(calls[0].options.body, form)
  assert.equal(calls[0].options.headers['Content-Type'], undefined)
})

test('una respuesta no 2xx lanza un error con estado y ruta', async () => {
  mockFetch({ ok: false, status: 404 })
  await assert.rejects(request('/analyses/x/report'), /Error 404 en GET \/analyses\/x\/report/)
})

test('una respuesta no 2xx con detalle del backend propaga error y conserva cause', async () => {
  const payload = { error: 'Ya hay un análisis o consulta del agente en curso.' }
  mockFetch({ ok: false, status: 409, json: async () => payload })
  await assert.rejects(
    request('/analyses/x/chat', { method: 'POST', body: { text: 'hola' } }),
    (err) => err.message === payload.error && err.cause === payload,
  )
})
