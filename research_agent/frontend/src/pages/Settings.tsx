import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/card';
import { Badge } from '../components/ui/badge';
import { AlertCircle, CheckCircle2 } from 'lucide-react';

interface SystemStatus {
  app: { environment: string; version: string };
  llm: { provider: string; primary_model: string; fast_model: string; gemini_api_key: string };
  search: { tavily_api_key: string };
  observability: { langsmith_tracing: boolean; langsmith_api_key: string };
  object_storage: { s3_endpoint: string; s3_access_key: string };
  budgets: Record<string, any>;
}

export default function Settings() {
  const { data: status, isLoading, isError } = useQuery<SystemStatus>({
    queryKey: ['system-status'],
    queryFn: () => api.get('/system/status'),
  });

  if (isLoading) {
    return (
      <div className="flex justify-center py-12">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-indigo-600"></div>
      </div>
    );
  }

  if (isError || !status) {
    return (
      <div className="rounded-md bg-red-50 p-4 border border-red-200">
        <div className="flex">
          <AlertCircle className="h-5 w-5 text-red-400" />
          <div className="ml-3">
            <h3 className="text-sm font-medium text-red-800">Failed to load system status. Check backend connection.</h3>
          </div>
        </div>
      </div>
    );
  }

  const StatusBadge = ({ val }: { val: string }) => {
    const isConfigured = val === 'configured';
    return (
      <Badge variant={isConfigured ? 'default' : 'destructive'} className={isConfigured ? 'bg-green-600 hover:bg-green-700' : ''}>
        {isConfigured ? <CheckCircle2 className="w-3 h-3 mr-1" /> : <AlertCircle className="w-3 h-3 mr-1" />}
        {val}
      </Badge>
    );
  };

  return (
    <div className="space-y-8 max-w-4xl mx-auto">
      <div>
        <h2 className="text-3xl font-bold tracking-tight">System Configuration</h2>
        <p className="text-neutral-500 mt-2">
          API keys and sensitive configurations are securely managed on the backend. 
          This dashboard provides the current operational status of external providers.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <CardTitle>Language Models (LLM)</CardTitle>
            <CardDescription>Provider and model settings</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex justify-between items-center py-2 border-b">
              <span className="text-sm font-medium text-neutral-700">Provider</span>
              <span className="text-sm text-neutral-900">{status.llm.provider}</span>
            </div>
            <div className="flex justify-between items-center py-2 border-b">
              <span className="text-sm font-medium text-neutral-700">Primary Model</span>
              <span className="text-sm text-neutral-900">{status.llm.primary_model}</span>
            </div>
            <div className="flex justify-between items-center py-2 border-b">
              <span className="text-sm font-medium text-neutral-700">Gemini API Key</span>
              <StatusBadge val={status.llm.gemini_api_key} />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>External Services</CardTitle>
            <CardDescription>Search and storage providers</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex justify-between items-center py-2 border-b">
              <span className="text-sm font-medium text-neutral-700">Tavily Search API Key</span>
              <StatusBadge val={status.search.tavily_api_key} />
            </div>
            <div className="flex justify-between items-center py-2 border-b">
              <span className="text-sm font-medium text-neutral-700">MinIO (S3) Endpoint</span>
              <span className="text-sm text-neutral-900 truncate max-w-[200px]">{status.object_storage.s3_endpoint}</span>
            </div>
            <div className="flex justify-between items-center py-2 border-b">
              <span className="text-sm font-medium text-neutral-700">S3 Access Key</span>
              <StatusBadge val={status.object_storage.s3_access_key} />
            </div>
          </CardContent>
        </Card>

        <Card className="md:col-span-2">
          <CardHeader>
            <CardTitle>Research Budgets</CardTitle>
            <CardDescription>Global rate limits and maximums</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              {Object.entries(status.budgets).map(([key, val]) => (
                <div key={key} className="bg-neutral-50 p-4 rounded-lg border border-neutral-100">
                  <div className="text-xs text-neutral-500 uppercase tracking-wider mb-1">
                    {key.replace(/_/g, ' ')}
                  </div>
                  <div className="text-xl font-semibold text-neutral-900">
                    {val}
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
