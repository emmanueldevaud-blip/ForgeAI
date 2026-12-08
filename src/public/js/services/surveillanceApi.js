import { ApiClient } from './api.js?v=2';

const surveillanceApi = new ApiClient('/domotique');

export function listSurveillanceCameras() { return surveillanceApi.get('/surveillance/cameras'); }
export function createSurveillanceCamera(payload) { return surveillanceApi.post('/surveillance/cameras', payload); }
export function updateSurveillanceCamera(id, payload) { return surveillanceApi.put(`/surveillance/cameras/${id}`, payload); }
export function deleteSurveillanceCamera(id) { return surveillanceApi.delete(`/surveillance/cameras/${id}`); }
export function testSurveillanceCamera(id) { return surveillanceApi.post(`/surveillance/cameras/${id}/test`, {}); }
export function getSurveillanceCapture(id) { return surveillanceApi.get(`/surveillance/cameras/${id}/capture`); }
export function startSurveillanceCapture(id) { return surveillanceApi.post(`/surveillance/cameras/${id}/capture/start`, {}); }
export function stopSurveillanceCapture(id) { return surveillanceApi.post(`/surveillance/cameras/${id}/capture/stop`, {}); }
export function listSurveillanceEvents(limit = 50) { return surveillanceApi.get(`/surveillance/events?limit=${limit}`); }
export function listSurveillanceRecordings(limit = 50) { return surveillanceApi.get(`/surveillance/recordings?limit=${limit}`); }
