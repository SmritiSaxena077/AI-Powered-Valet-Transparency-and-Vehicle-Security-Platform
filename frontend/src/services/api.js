import axios from 'axios';

const api = axios.create({
  baseURL: '/api',
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor to inject JWT bearer token
api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('valet_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response interceptor to catch unauthorized errors
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response && error.response.status === 401) {
      // Token expired or invalid
      if (!window.location.pathname.includes('/login') && !window.location.pathname.includes('/register')) {
        localStorage.removeItem('valet_token');
        localStorage.removeItem('valet_user');
      }
    }
    return Promise.reject(error);
  }
);

// ---------------- API SERVICES ----------------

export const authService = {
  login: (credentials) => api.post('/auth/login', credentials),
  register: (userData) => api.post('/auth/register', userData),
  getMe: () => api.get('/auth/me'),
};

export const vehicleService = {
  getAll: () => api.get('/vehicles'),
  getById: (id) => api.get(`/vehicles/${id}`),
  create: (data) => api.post('/vehicles', data),
};

export const ticketService = {
  getAll: (status) => api.get('/tickets', { params: { status_filter: status } }),
  getById: (idOrUuid) => api.get(`/tickets/${idOrUuid}`),
  getQrCode: (idOrUuid) => api.get(`/tickets/${idOrUuid}/qr`),
  create: (data) => api.post('/tickets', data),
  assignSlot: (ticketId, data) => api.put(`/tickets/${ticketId}/assign-slot`, data),
  updateStatus: (ticketId, data) => api.put(`/tickets/${ticketId}/status`, data),
  pay: (ticketId, paymentMethod = 'card') => api.post(`/tickets/${ticketId}/pay?payment_method=${encodeURIComponent(paymentMethod)}`),
};

export const parkingService = {
  getSlots: (section, status) => api.get('/parking/slots', { params: { section, status_filter: status } }),
  getStats: () => api.get('/parking/stats'),
  createSlot: (data) => api.post('/parking/slots', data),
  toggleStatus: (slotId) => api.put(`/parking/slots/${slotId}/toggle-status`),
};

export const inspectionService = {
  uploadImage: (ticketId, formData) => api.post(`/inspection/upload/${ticketId}`, formData, {
    headers: { 'Content-Type': 'multipart/form-data' }
  }),
  getReport: (ticketId) => api.get(`/inspection/ticket/${ticketId}`),
  compareDamages: (ticketId, angle) => {
    const formData = new FormData();
    formData.append('angle', angle);
    return api.post(`/inspection/compare/${ticketId}`, formData);
  },
};

export const trackingService = {
  getGeofence: () => api.get('/tracking/geofence'),
  getHistory: (ticketId, limit = 50) => api.get(`/tracking/ticket/${ticketId}`, { params: { limit } }),
  logGps: (data) => api.post('/tracking/log', data),
  simulate: (ticketId, scenario) => api.post(`/tracking/simulate/${ticketId}?scenario=${scenario}`),
};

export const securityService = {
  getAlerts: (status, severity) => api.get('/security/alerts', { params: { status_filter: status, severity_filter: severity } }),
  resolveAlert: (alertId, notes) => api.put(`/security/alerts/${alertId}/resolve`, { resolution_notes: notes }),
  getSummary: () => api.get('/security/summary'),
};

export const retrievalService = {
  request: (data) => api.post('/retrieval/request', data),
  getQueue: () => api.get('/retrieval/queue'),
  updateStatus: (requestId, status, staffId) => api.put(`/retrieval/${requestId}/status?new_status=${status}${staffId ? `&staff_id=${staffId}` : ''}`),
};

export const predictionService = {
  estimate: (features) => api.post('/predictions/estimate', features),
  getMetrics: () => api.get('/predictions/metrics'),
  retrain: () => api.post('/predictions/retrain'),
};

export const adminService = {
  getKPIs: () => api.get('/admin/kpis'),
  getCharts: () => api.get('/admin/analytics/charts'),
  getStaff: () => api.get('/admin/staff'),
  getCustomers: () => api.get('/admin/customers'),
  getLogs: (limit = 50) => api.get('/admin/logs', { params: { limit } }),
};

export const notificationService = {
  getAll: () => api.get('/notifications'),
};

export default api;
