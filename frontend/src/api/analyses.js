import { request } from './client.js'

export const listAnalyses = (signal) => request('/analyses', { signal })

export function createAnalysis({
  oldFile,
  newFile,
  projectName,
  engines,
  bsim = true,
  bsimFull = true,
  forceDiff = false,
  minFuncLen = 10,
  baseAddress = null,
  noSymbols = false,
  provider,
  model,
  maxIterations,
  decompilerTimeout,
  contextThreshold,
  dynamicAnalysis,
}) {
  const form = new FormData()
  form.append('old', oldFile)
  form.append('new', newFile)
  form.append('project_name', projectName)
  engines.forEach((engine) => form.append('engines', engine))
  form.append('bsim', String(Boolean(bsim)))
  form.append('bsim_full', String(Boolean(bsim && bsimFull)))
  form.append('force_diff', String(Boolean(forceDiff)))
  form.append('min_func_len', String(minFuncLen))
  if (baseAddress !== null && baseAddress !== undefined && String(baseAddress).trim() !== '') {
    form.append('base_address', String(baseAddress).trim())
  }
  form.append('no_symbols', String(Boolean(noSymbols)))
  form.append('provider', provider)
  if (model) form.append('model', model)
  form.append('max_iterations', String(maxIterations))
  form.append('decompiler_timeout', String(decompilerTimeout))
  if (contextThreshold) form.append('context_threshold', String(contextThreshold))
  if (dynamicAnalysis?.enabled || dynamicAnalysis?.model_enabled) {
    form.append('dynamic_analysis', JSON.stringify(dynamicAnalysis))
  }
  return request('/analyses', { method: 'POST', body: form })
}

export const getReport = (id, signal) => request(`/analyses/${id}/report`, { signal })

export const getTraces = (id, signal) => request(`/analyses/${id}/traces`, { signal })

export const listJsonFiles = (id, signal) =>
  request(`/analyses/${encodeURIComponent(id)}/json-files`, { signal })

export const getJsonFileContent = (id, path, signal) =>
  request(`/analyses/${encodeURIComponent(id)}/json-files/content?path=${encodeURIComponent(path)}`, { signal })

export const sendMessage = (id, { text, provider, model }) =>
  request(`/analyses/${id}/chat`, { method: 'POST', body: { text, provider, model } })

export const deleteAnalysis = (id) =>
  request(`/analyses/${encodeURIComponent(id)}/delete`, { method: 'POST' })
