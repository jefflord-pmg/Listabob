import axios from 'axios';

/** Fired when the server rejects our session, so the app can show the login page. */
export const UNAUTHORIZED_EVENT = 'listabob:unauthorized';

const api = axios.create({
  baseURL: '/api',
  headers: {
    'Content-Type': 'application/json',
  },
});

api.interceptors.response.use(undefined, (error) => {
  if (error.response?.status === 401) {
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
  }
  return Promise.reject(error);
});

export default api;
