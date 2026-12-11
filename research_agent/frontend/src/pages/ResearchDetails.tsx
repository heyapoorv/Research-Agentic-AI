import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { api, SSE_URL } from '../api/client';
import type { ResearchProject, Source, Claim, Report } from '../types/research';
import { FileText, CheckCircle, Database, RefreshCw, Check, Loader2, ArrowRight, Trash2 } from 'lucide-react';
import { SourcesModal, ClaimsModal, ContradictionsModal } from '../components/Modals';
import { Card, CardHeader, CardTitle, CardContent } from '../components/ui/card';
import { Button } from '../components/ui/button';
import { Badge } from '../components/ui/badge';
import { ScrollArea } from '../components/ui/scroll-area';
import { Clock, Activity } from 'lucide-react';

const API_URL = SSE_URL;

export default function ResearchDetails() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const deleteProjectMutation = useMutation({
    mutationFn: (projectId: string) => api.delete(`/research/${projectId}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['projects'] });
      navigate('/');
    }
  });

  const handleDelete = () => {
    if (window.confirm(`Are you sure you want to permanently delete this project?`)) {
      if (id) deleteProjectMutation.mutate(id);
    }
  };

  const ACTIVE_STATUSES = ['pending', 'planning', 'researching', 'verifying', 'synthesizing', 'reporting'];

  const { data: project } = useQuery<ResearchProject>({
    queryKey: ['project', id],
    queryFn: () => api.get(`/research/${id}`),
  });

  const { data: runs } = useQuery<any[]>({
    queryKey: ['runs', id],
    queryFn: () => api.get(`/research/${id}/runs`).catch(() => []),
    refetchInterval: (query) => {
      const data = query.state.data;
      const currentStatus = data && data.length > 0 ? data[0].status : null;
      // Poll every 3 seconds while the run is in an active state
      return currentStatus && ACTIVE_STATUSES.includes(currentStatus.toLowerCase()) ? 3000 : false;
    },
  });

  const runId = runs && runs.length > 0 ? runs[0].id : null;
  const runStatus = runs && runs.length > 0 ? runs[0].status : null;

  const { data: sources = [] } = useQuery<Source[]>({
    queryKey: ['sources', id, runId],
    queryFn: () => api.get(`/research/${id}/runs/${runId}/sources`),
    enabled: !!runId,
  });

  const { data: claims = [] } = useQuery<Claim[]>({
    queryKey: ['claims', id, runId],
    queryFn: () => api.get(`/research/${id}/runs/${runId}/claims`),
    enabled: !!runId,
  });

  const { data: report } = useQuery<Report>({
    queryKey: ['report', id, runId],
    queryFn: () => api.get(`/research/${id}/runs/${runId}/report`),
    enabled: !!runId && (runStatus === 'completed' || runStatus === 'awaiting_review'),
  });

  const [events, setEvents] = useState<any[]>([]);
  const [isSourcesOpen, setIsSourcesOpen] = useState(false);
  const [isClaimsOpen, setIsClaimsOpen] = useState(false);
  const [isContradictionsOpen, setIsContradictionsOpen] = useState(false);

  useEffect(() => {
    if (!runId) return;
    
    const token = localStorage.getItem('token');
    // EventSource cannot set custom headers, so we pass the JWT token as a query param
    const sseUrl = `${API_URL}/research/${id}/runs/${runId}/events${token ? `?token=${encodeURIComponent(token)}` : ''}`;
    const eventSource = new EventSource(sseUrl);
    
    eventSource.onmessage = (e) => {
      // keepalive pings come as comments (start with ':'), ignore them
      if (!e.data || e.data.startsWith(':')) return;
      try {
        const parsed = JSON.parse(e.data);
        setEvents((prev) => [...prev, parsed]);
        
        // Refresh queries on key events
        const ev = parsed.event;
        if (ev === 'node_complete') {
          // Force runs to re-fetch so runStatus updates and the progress bar moves
          queryClient.invalidateQueries({ queryKey: ['runs', id] });
        }
        if (ev === 'research_completed') {
          queryClient.invalidateQueries({ queryKey: ['runs', id] });
          queryClient.invalidateQueries({ queryKey: ['report', id, runId] });
          queryClient.invalidateQueries({ queryKey: ['sources', id, runId] });
          queryClient.invalidateQueries({ queryKey: ['claims', id, runId] });
        }
        if (ev === 'human_approval_required') {
          queryClient.invalidateQueries({ queryKey: ['runs', id] });
          queryClient.invalidateQueries({ queryKey: ['report', id, runId] });
        }
      } catch (err) {
        console.error('Failed to parse SSE event:', e.data, err);
      }
    };

    eventSource.onerror = (err) => {
      console.warn('SSE connection error, closing:', err);
      eventSource.close();
    };

    return () => {
      eventSource.close();
    };
  }, [id, runId, queryClient]);

  const approveMutation = useMutation({
    mutationFn: () => api.post(`/research/${id}/runs/${runId}/approve`, { notes: "Approved by user" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['runs', id] }),
  });

  const reviseMutation = useMutation({
    mutationFn: (feedback: string) => api.post(`/research/${id}/runs/${runId}/revise`, { 
      decision: "revise", 
      notes: feedback 
    }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['runs', id] }),
  });

  const getStatusColor = (status: string) => {
    if (!status) return 'bg-neutral-100 text-neutral-800';
    switch(status.toLowerCase()) {
      case 'active': case 'planning': case 'researching': case 'synthesizing': 
        return 'bg-blue-100 text-blue-800';
      case 'awaiting_review': return 'bg-yellow-100 text-yellow-800';
      case 'completed': return 'bg-green-100 text-green-800';
      case 'failed': return 'bg-red-100 text-red-800';
      default: return 'bg-neutral-100 text-neutral-800';
    }
  };

  const contradictionsCount = claims.filter(c => c.status === 'contradicted').length;

  const getRunProgress = (status: string | null) => {
    if (!status) return { percent: 0, text: 'Initializing...', color: 'bg-indigo-500' };
    switch (status.toLowerCase()) {
      case 'pending': return { percent: 5, text: 'Pending...', color: 'bg-indigo-500' };
      case 'planning': return { percent: 15, text: 'Planning research strategy...', color: 'bg-blue-500' };
      case 'researching': return { percent: 35, text: 'Extracting data from sources...', color: 'bg-blue-500' };
      case 'verifying': return { percent: 55, text: 'Verifying claims and cross-referencing...', color: 'bg-indigo-500' };
      case 'synthesizing': return { percent: 75, text: 'Synthesizing verified data...', color: 'bg-purple-500' };
      case 'reporting': return { percent: 90, text: 'Drafting final report...', color: 'bg-purple-500' };
      case 'awaiting_review': return { percent: 95, text: 'Awaiting human review', color: 'bg-yellow-500' };
      case 'completed': return { percent: 100, text: 'Completed', color: 'bg-green-500' };
      case 'failed': return { percent: 100, text: 'Failed', color: 'bg-red-500' };
      case 'cancelled': return { percent: 100, text: 'Cancelled', color: 'bg-neutral-500' };
      default: return { percent: 0, text: 'Unknown status', color: 'bg-neutral-500' };
    }
  };

  const progress = getRunProgress(runStatus);

  const currentRun = runs && runs.length > 0 ? runs[0] : null;
  const elapsedLabel = (() => {
    if (!currentRun?.created_at || !currentRun?.updated_at) return '--';
    const ms = Math.max(0, new Date(currentRun.updated_at).getTime() - new Date(currentRun.created_at).getTime());
    const secs = Math.floor(ms / 1000);
    const mins = Math.floor(secs / 60);
    return mins > 0 ? `${mins}m ${secs % 60}s` : `${secs}s`;
  })();

  return (
    <div className="space-y-6 max-w-[1400px] mx-auto animate-in fade-in duration-500 bg-gradient-to-br from-indigo-50/30 via-white to-purple-50/30 min-h-screen p-6 rounded-3xl">
      {/* Header section */}
      <div className="flex flex-col md:flex-row md:items-start justify-between gap-4">
        <div>
          <h2 className="text-3xl font-bold text-neutral-900 tracking-tight">{project?.title || 'Loading...'}</h2>
          <p className="text-neutral-500 mt-2 max-w-3xl leading-relaxed">{project?.description}</p>
        </div>
        <div className="flex space-x-3 mt-2 md:mt-0">
          <Button 
            variant="outline" 
            className="border-red-200 text-red-600 hover:bg-red-50" 
            onClick={handleDelete}
            disabled={deleteProjectMutation.isPending}
          >
            {deleteProjectMutation.isPending ? (
              <Loader2 className="w-4 h-4 mr-2 animate-spin" />
            ) : (
              <Trash2 className="w-4 h-4 mr-2" />
            )}
            {deleteProjectMutation.isPending ? 'Deleting...' : 'Delete'}
          </Button>
          <Badge variant="outline" className={`px-3 py-1 border-transparent ${getStatusColor(project?.status || '')}`}>
            Project: {project?.status}
          </Badge>
          {runStatus && (
            <Badge variant="outline" className={`px-3 py-1 border-transparent ${getStatusColor(runStatus)}`}>
              Run: {runStatus}
            </Badge>
          )}
        </div>
      </div>

      {runStatus && (
        <div className="bg-white/60 backdrop-blur-md p-5 rounded-2xl border border-white/50 shadow-sm ring-1 ring-black/5">
          <div className="flex justify-between items-center mb-2">
            <span className="text-sm font-medium text-neutral-700">{progress.text}</span>
            <span className="text-sm font-bold text-neutral-900">{progress.percent}%</span>
          </div>
          <div className="w-full bg-neutral-100 rounded-full h-2.5 overflow-hidden">
            <div 
              className={`h-2.5 rounded-full transition-all duration-1000 ease-out ${progress.color} ${progress.percent < 100 ? 'animate-pulse' : ''}`}
              style={{ width: `${progress.percent}%` }}
            ></div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        
        {/* Left Column - Report */}
        <div className="lg:col-span-8 space-y-6">
          <Card className="shadow-lg border-white/50 bg-white/70 backdrop-blur-xl rounded-2xl overflow-hidden ring-1 ring-black/5">
            <CardHeader className="flex flex-row items-center justify-between border-b border-indigo-100/50 bg-indigo-50/30 pb-4">
              <div className="flex items-center space-x-2">
                <FileText className="w-5 h-5 text-indigo-500" />
                <CardTitle className="text-lg">Final Synthesis Report</CardTitle>
              </div>
              
              {runStatus === 'awaiting_review' && (
                <div className="flex space-x-2">
                  <Button variant="outline" size="sm" onClick={() => reviseMutation.mutate("Please revise and expand.")} disabled={reviseMutation.isPending}>
                    {reviseMutation.isPending ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <RefreshCw className="w-4 h-4 mr-2" />}
                    Revise
                  </Button>
                  <Button size="sm" className="bg-green-600 hover:bg-green-700" onClick={() => approveMutation.mutate()} disabled={approveMutation.isPending}>
                    {approveMutation.isPending ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Check className="w-4 h-4 mr-2" />}
                    Approve Report
                  </Button>
                </div>
              )}
            </CardHeader>
            <CardContent className="p-0">
              <div className="min-h-[400px] p-8 prose prose-neutral max-w-none prose-headings:font-bold prose-a:text-indigo-600">
                {report?.executive_summary ? (
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                    {report.executive_summary}
                  </ReactMarkdown>
                ) : (
                  <div className="flex flex-col items-center justify-center h-[300px] text-neutral-400">
                    <Loader2 className="w-8 h-8 animate-spin mb-4 text-indigo-300" />
                    <p>Report generation is currently pending or run is in progress...</p>
                  </div>
                )}
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Right Column - Status and Data */}
        <div className="lg:col-span-4 space-y-6">
          
          {/* New Metrics Dashboard Panel */}
          <div className="grid grid-cols-2 gap-4">
            <Card className="shadow-md border-white/50 bg-white/70 backdrop-blur-xl rounded-2xl ring-1 ring-black/5">
              <CardContent className="p-4 flex flex-col items-center justify-center text-center">
                <Clock className="w-6 h-6 text-indigo-400 mb-2" />
                <div className="text-2xl font-bold text-neutral-800">{elapsedLabel}</div>
                <div className="text-xs text-neutral-500 uppercase tracking-wide">Execution Time</div>
              </CardContent>
            </Card>
            <Card className="shadow-md border-white/50 bg-white/70 backdrop-blur-xl rounded-2xl ring-1 ring-black/5">
              <CardContent className="p-4 flex flex-col items-center justify-center text-center">
                <Activity className="w-6 h-6 text-purple-400 mb-2" />
                <div className="text-2xl font-bold text-neutral-800">{events.length}</div>
                <div className="text-xs text-neutral-500 uppercase tracking-wide">Agent Events</div>
              </CardContent>
            </Card>
          </div>

          {/* Data Explorers */}
          <Card className="shadow-md border-white/50 bg-white/70 backdrop-blur-xl rounded-2xl overflow-hidden ring-1 ring-black/5">
            <CardHeader className="pb-3 border-b border-indigo-100/50 bg-indigo-50/30">
              <CardTitle className="text-sm font-semibold flex items-center text-neutral-700 uppercase tracking-wider">
                <Database className="w-4 h-4 mr-2 text-indigo-500" />
                Knowledge Base
              </CardTitle>
            </CardHeader>
            <CardContent className="p-0 divide-y divide-neutral-100">
              <button onClick={() => setIsSourcesOpen(true)} className="w-full flex items-center justify-between p-4 hover:bg-neutral-50 transition-colors group">
                <span className="font-medium text-neutral-700 group-hover:text-neutral-900">Sources Extracted</span>
                <div className="flex items-center">
                  <Badge variant="secondary" className="mr-2">{sources.length}</Badge>
                  <ArrowRight className="w-4 h-4 text-neutral-400 group-hover:text-indigo-500 transition-colors" />
                </div>
              </button>
              <button onClick={() => setIsClaimsOpen(true)} className="w-full flex items-center justify-between p-4 hover:bg-neutral-50 transition-colors group">
                <span className="font-medium text-neutral-700 group-hover:text-neutral-900">Fact Claims</span>
                <div className="flex items-center">
                  <Badge variant="secondary" className="mr-2">{claims.length}</Badge>
                  <ArrowRight className="w-4 h-4 text-neutral-400 group-hover:text-indigo-500 transition-colors" />
                </div>
              </button>
              <button onClick={() => setIsContradictionsOpen(true)} className="w-full flex items-center justify-between p-4 hover:bg-red-50/50 transition-colors group">
                <span className={`font-medium ${contradictionsCount > 0 ? 'text-red-700' : 'text-neutral-700'} group-hover:text-neutral-900`}>Contradictions</span>
                <div className="flex items-center">
                  {contradictionsCount > 0 && (
                    <Badge variant="destructive" className="mr-2">{contradictionsCount}</Badge>
                  )}
                  {contradictionsCount === 0 && (
                    <Badge variant="secondary" className="mr-2 bg-green-100 text-green-700">0</Badge>
                  )}
                  <ArrowRight className="w-4 h-4 text-neutral-400 group-hover:text-indigo-500 transition-colors" />
                </div>
              </button>
            </CardContent>
          </Card>

          {/* Timeline */}
          <Card className="shadow-md border-white/50 bg-white/70 backdrop-blur-xl rounded-2xl flex flex-col h-[500px] ring-1 ring-black/5">
            <CardHeader className="pb-3 border-b border-green-100/50 bg-green-50/30">
              <CardTitle className="text-sm font-semibold flex items-center text-neutral-700 uppercase tracking-wider">
                <CheckCircle className="w-4 h-4 mr-2 text-green-500" />
                Agent Timeline
              </CardTitle>
            </CardHeader>
            <ScrollArea className="flex-1 p-4">
              <div className="space-y-4">
                 {events.length === 0 ? (
                   <div className="text-sm text-neutral-500 italic text-center py-8">Waiting for agent to start...</div>
                 ) : (
                   events.map((ev, idx) => {
                     const isError = ev.event.includes('error') || ev.event.includes('failed');
                     return (
                       <div key={idx} className="relative pl-6 pb-4 last:pb-0">
                         {/* Timeline Line */}
                         {idx !== events.length - 1 && (
                           <div className="absolute left-1.5 top-2 bottom-0 w-px bg-neutral-200"></div>
                         )}
                         {/* Timeline Dot */}
                         <div className={`absolute left-0 top-1.5 w-3 h-3 rounded-full border-2 border-white ${isError ? 'bg-red-500' : 'bg-indigo-500 ring-2 ring-indigo-100'}`}></div>
                         
                         <div className="bg-white border border-neutral-100 rounded-lg p-3 shadow-sm text-sm">
                           <span className={`font-semibold block ${isError ? 'text-red-700' : 'text-neutral-900'}`}>
                             {ev.node || ev.event.replace(/_/g, ' ')}
                           </span>
                           <pre className="text-xs mt-2 text-neutral-600 bg-neutral-50 p-2 rounded overflow-x-auto whitespace-pre-wrap font-mono border border-neutral-100">
                             {JSON.stringify(ev.data, null, 2)}
                           </pre>
                         </div>
                       </div>
                     );
                   })
                 )}
              </div>
            </ScrollArea>
          </Card>
        </div>
      </div>

      <SourcesModal isOpen={isSourcesOpen} onClose={() => setIsSourcesOpen(false)} sources={sources} />
      <ClaimsModal isOpen={isClaimsOpen} onClose={() => setIsClaimsOpen(false)} claims={claims} />
      <ContradictionsModal isOpen={isContradictionsOpen} onClose={() => setIsContradictionsOpen(false)} claims={claims} />
    </div>
  );
}
