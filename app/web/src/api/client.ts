import createClient from 'openapi-fetch';
import type { paths } from './schema';
import { getClientId } from '../state/clientId';

export const api = createClient<paths>({ baseUrl: '/' });

// the anonymous client id goes with every call (history is tied to it)
api.use({
  onRequest({ request }) {
    request.headers.set('X-Client-Id', getClientId());
    return request;
  },
});
