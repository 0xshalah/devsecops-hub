/** Minimal typed client for the documented v1 API. */
export type Status = {
  status: 'ok' | 'degraded';
  service: string;
  version: string;
  uptime_seconds: number;
  maintenance: boolean;
  components: { database: 'up' | 'down' };
};

export class DevSecOpsHubError extends Error {
  constructor(
    public readonly status: number,
    public readonly body: string
  ) {
    super(`HTTP ${status}: ${body.slice(0, 300)}`);
  }
}

export class Client {
  private readonly baseUrl: string;

  constructor(
    baseUrl = 'http://127.0.0.1:8000',
    private readonly token?: string
  ) {
    this.baseUrl = baseUrl.replace(/\/$/, '');
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    headers.set('Accept', 'application/json');
    if (this.token) headers.set('Authorization', `Bearer ${this.token}`);
    if (init.body) headers.set('Content-Type', 'application/json');
    const response = await fetch(`${this.baseUrl}${path}`, { ...init, headers });
    if (!response.ok) throw new DevSecOpsHubError(response.status, await response.text());
    return (await response.json()) as T;
  }

  health(): Promise<{ status: string }> {
    return this.request('/health');
  }

  status(): Promise<Status> {
    return this.request('/api/v1/status');
  }

  findings(page = 1, pageSize = 20): Promise<{ items: unknown[]; total: number }> {
    return this.request(`/api/v1/findings?page=${page}&page_size=${pageSize}`);
  }

  ingestSarif(serviceName: string, sarif: unknown): Promise<{ scan_run_id: string }> {
    return this.request('/api/v1/ingest/sarif', {
      method: 'POST',
      body: JSON.stringify({ service_name: serviceName, sarif })
    });
  }
}
