import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useMutation } from '@tanstack/react-query';
import { api } from '../api/client';
import { ArrowLeft, Sparkles, Loader2 } from 'lucide-react';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '../components/ui/card';
import { Label } from '../components/ui/label';

export default function ResearchCreate() {
  const navigate = useNavigate();
  const [title, setTitle] = useState('');
  const [query, setQuery] = useState('');

  const createProject = useMutation({
    mutationFn: async () => {
      // Create Project first
      const project = await api.post('/research', { title, description: query });
      // Create Run
      const run = await api.post(`/research/${project.id}/runs`, { query });
      // Start Run
      await api.post(`/research/${project.id}/runs/${run.id}/start`, {});
      return project.id;
    },
    onSuccess: (projectId) => {
      navigate(`/research/${projectId}`);
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!title || !query) return;
    createProject.mutate();
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
      <div className="flex items-center space-x-4 mb-8">
        <Link to="/research" className="text-neutral-400 hover:text-neutral-900 transition-colors p-2 rounded-full hover:bg-neutral-100">
          <ArrowLeft className="w-5 h-5" />
        </Link>
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-neutral-900">Initialize Agent</h2>
          <p className="text-sm text-neutral-500">Deploy an autonomous researcher for your query</p>
        </div>
      </div>

      <Card className="border-neutral-200 shadow-sm">
        <form onSubmit={handleSubmit}>
          <CardHeader>
            <CardTitle>Research Directive</CardTitle>
            <CardDescription>
              Provide clear and specific instructions. The agent will autonomously search, synthesize, and cite sources based on this directive.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label htmlFor="title" className="text-neutral-900 font-semibold">Project Title</Label>
              <Input
                id="title"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
                className="bg-neutral-50 border-neutral-200 focus:bg-white text-base py-6"
                placeholder="e.g. Impact of Quantum Computing on Cryptography (2026)"
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="query" className="text-neutral-900 font-semibold">Core Research Question</Label>
              <textarea
                id="query"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                required
                rows={5}
                className="flex w-full rounded-md border border-neutral-200 bg-neutral-50 px-3 py-3 text-base shadow-sm transition-colors file:border-0 file:bg-transparent file:text-sm file:font-medium file:text-neutral-950 placeholder:text-neutral-500 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-indigo-500 focus-visible:bg-white disabled:cursor-not-allowed disabled:opacity-50 resize-y"
                placeholder="Detail exactly what you want the agent to uncover, analyze, or summarize..."
              />
            </div>
          </CardContent>
          <CardFooter className="bg-neutral-50 border-t border-neutral-100 py-4 flex justify-between items-center rounded-b-xl">
             <div className="text-xs text-neutral-500 flex items-center">
               <Sparkles className="w-3 h-3 text-indigo-500 mr-1" />
               Agent consumes ~5-15 search queries per run.
             </div>
             <Button
               type="submit"
               size="lg"
               disabled={createProject.isPending || !title || !query}
               className="bg-indigo-600 hover:bg-indigo-700 text-white min-w-[200px]"
             >
               {createProject.isPending ? (
                 <>
                   <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                   Deploying Agent...
                 </>
               ) : (
                 <>
                   Start Autonomous Research
                 </>
               )}
             </Button>
          </CardFooter>
        </form>
      </Card>
    </div>
  );
}
