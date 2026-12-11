import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Plus, Clock, Search, Beaker, Trash2, Loader2 } from 'lucide-react';
import { api } from '../api/client';
import type { ResearchProject } from '../types/research';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '../components/ui/card';
import { Badge } from '../components/ui/badge';

export default function Dashboard() {
  const queryClient = useQueryClient();

  const { data: projects, isLoading, isError } = useQuery<ResearchProject[]>({
    queryKey: ['projects'],
    queryFn: () => api.get('/research'),
  });

  const deleteProjectMutation = useMutation({
    mutationFn: (projectId: string) => api.delete(`/research/${projectId}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['projects'] });
    }
  });

  const handleDelete = (e: React.MouseEvent, projectId: string, title: string) => {
    e.preventDefault();
    if (window.confirm(`Are you sure you want to permanently delete the project "${title}"?`)) {
      deleteProjectMutation.mutate(projectId);
    }
  };

  const getStatusColor = (status: string) => {
    switch(status.toLowerCase()) {
      case 'active': return 'bg-green-100 text-green-800 border-green-200';
      case 'archived': return 'bg-neutral-100 text-neutral-800 border-neutral-200';
      case 'completed': return 'bg-blue-100 text-blue-800 border-blue-200';
      case 'failed': return 'bg-red-100 text-red-800 border-red-200';
      default: return 'bg-neutral-100 text-neutral-800 border-neutral-200';
    }
  };

  return (
    <div className="space-y-8">
      <div className="flex justify-between items-end">
        <div>
          <h2 className="text-3xl font-bold tracking-tight text-neutral-900">Projects</h2>
          <p className="text-neutral-500 mt-2">Manage and monitor your autonomous research agents.</p>
        </div>
        <Link to="/research/new">
          <Button size="lg" className="bg-indigo-600 hover:bg-indigo-700 text-white font-medium">
            <Plus className="w-4 h-4 mr-2" />
            New Research
          </Button>
        </Link>
      </div>

      <div className="flex items-center space-x-2">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-neutral-400" />
          <Input placeholder="Search projects..." className="pl-9 bg-white border-neutral-200" />
        </div>
      </div>

      {isLoading && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {[1, 2, 3].map(i => (
             <Card key={i} className="animate-pulse h-48 bg-neutral-100 border-none"></Card>
          ))}
        </div>
      )}

      {isError && (
        <Card className="bg-red-50 border-red-200">
          <CardContent className="pt-6 text-red-800 flex items-center">
            Failed to load projects. Ensure the backend is running.
          </CardContent>
        </Card>
      )}

      {projects?.length === 0 && (
        <div className="text-center py-20 border-2 border-dashed border-neutral-200 rounded-xl bg-neutral-50">
          <Beaker className="mx-auto h-12 w-12 text-neutral-400 mb-4" />
          <h3 className="text-lg font-medium text-neutral-900">No research projects</h3>
          <p className="mt-1 text-neutral-500 max-w-sm mx-auto">Get started by creating a new autonomous research run to gather insights.</p>
          <Link to="/research/new">
            <Button variant="outline" className="mt-6 border-neutral-300">Create Project</Button>
          </Link>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {projects?.map((project) => (
          <Link 
            to={`/research/${project.id}`} 
            key={project.id} 
            className="group block h-full animate-in fade-in zoom-in-95 duration-300"
            style={{ animationFillMode: 'both' }}
          >
            <Card className="h-full transition-all duration-300 hover:shadow-xl hover:-translate-y-1 hover:border-indigo-400/50 bg-white border-neutral-200/60 flex flex-col overflow-hidden relative">
              <div className="absolute inset-0 bg-gradient-to-br from-indigo-50/50 via-transparent to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-300" />
              <CardHeader className="pb-3 relative z-10">
                <div className="flex justify-between items-start mb-2">
                  <Badge variant="outline" className={`${getStatusColor(project.status)} font-medium shadow-sm`}>
                    {project.status.toUpperCase()}
                  </Badge>
                  <div className="flex items-center space-x-3 bg-white/80 backdrop-blur-sm px-2 py-1 rounded-full shadow-sm border border-neutral-100">
                    <div className="flex items-center text-[10px] font-medium tracking-wide text-neutral-500 uppercase">
                      <Clock className="w-3 h-3 mr-1" />
                      {new Date(project.created_at).toLocaleDateString()}
                    </div>
                    <button 
                      onClick={(e) => handleDelete(e, project.id, project.title)}
                      disabled={deleteProjectMutation.isPending && deleteProjectMutation.variables === project.id}
                      className={`text-neutral-400 hover:text-red-500 hover:bg-red-50 transition-all p-1.5 rounded-full ${deleteProjectMutation.isPending && deleteProjectMutation.variables === project.id ? 'opacity-50 cursor-not-allowed' : ''}`}
                      title="Delete Project"
                    >
                      {deleteProjectMutation.isPending && deleteProjectMutation.variables === project.id ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <Trash2 className="w-3.5 h-3.5" />
                      )}
                    </button>
                  </div>
                </div>
                <CardTitle className="text-xl font-bold tracking-tight text-neutral-900 group-hover:text-indigo-600 transition-colors line-clamp-2 leading-tight">
                  {project.title}
                </CardTitle>
                <CardDescription className="line-clamp-2 mt-2 text-neutral-500 leading-relaxed">
                  {project.description || 'No description provided'}
                </CardDescription>
              </CardHeader>
              <div className="flex-1"></div>
              <CardContent className="pt-0 pb-5 relative z-10">
                 <div className="w-full bg-neutral-100 rounded-full h-1.5 mb-2 mt-4 overflow-hidden">
                   <div className="bg-indigo-500 h-1.5 rounded-full transition-all duration-1000 ease-out" style={{ width: project.status === 'active' ? '50%' : '100%' }}></div>
                 </div>
                 <span className="text-[11px] uppercase tracking-wider text-neutral-500 font-semibold">
                   {project.status === 'active' ? 'In Progress' : project.status === 'archived' ? 'Archived' : 'Completed'}
                 </span>
              </CardContent>
            </Card>
          </Link>
        ))}
      </div>
    </div>
  );
}
