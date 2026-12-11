import type { Source, Claim } from '../types/research';
import { ExternalLink, AlertTriangle } from 'lucide-react';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "./ui/dialog";
import { Badge } from "./ui/badge";
import { ScrollArea } from "./ui/scroll-area";

interface ModalProps {
  isOpen: boolean;
  onClose: () => void;
  title: string;
  children: React.ReactNode;
}

function BaseModal({ isOpen, onClose, title, children }: ModalProps) {
  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-[700px] max-h-[85vh] flex flex-col p-0 overflow-hidden">
        <DialogHeader className="px-6 py-4 border-b">
          <DialogTitle>{title}</DialogTitle>
        </DialogHeader>
        <ScrollArea className="flex-1 p-6 bg-neutral-50/50">
          {children}
        </ScrollArea>
      </DialogContent>
    </Dialog>
  );
}

export function SourcesModal({ isOpen, onClose, sources }: { isOpen: boolean; onClose: () => void; sources: Source[] }) {
  return (
    <BaseModal isOpen={isOpen} onClose={onClose} title={`Research Sources (${sources.length})`}>
      <div className="flex flex-col space-y-4">
        {sources.length === 0 ? (
          <p className="text-neutral-500 text-sm text-center py-8">No sources collected yet.</p>
        ) : (
          sources.map((source) => (
            <div key={source.id} className="border border-neutral-200 rounded-lg p-4 bg-white shadow-sm transition-all hover:border-indigo-200">
              <div className="flex justify-between items-start">
                <h4 className="text-md font-semibold text-neutral-900 leading-tight">{source.title || source.url}</h4>
                <a href={source.url} target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:text-indigo-500 ml-4 flex-shrink-0 bg-indigo-50 p-1.5 rounded-md">
                  <ExternalLink className="w-4 h-4" />
                </a>
              </div>
              <div className="flex items-center space-x-2 mt-2">
                {source.domain && <Badge variant="secondary" className="text-xs bg-neutral-100">{source.domain}</Badge>}
                {source.reliability && <Badge variant="outline" className="text-xs">Reliability: {source.reliability}</Badge>}
              </div>
              {source.published_date && <p className="text-xs text-neutral-500 mt-2">Published: {source.published_date}</p>}
              {(source.content || source.raw_content) && (
                <p className="text-sm text-neutral-700 mt-3 line-clamp-4 bg-neutral-50 p-3 rounded-md border border-neutral-100">
                  {source.content || source.raw_content}
                </p>
              )}
            </div>
          ))
        )}
      </div>
    </BaseModal>
  );
}

export function ClaimsModal({ isOpen, onClose, claims }: { isOpen: boolean; onClose: () => void; claims: Claim[] }) {
  return (
    <BaseModal isOpen={isOpen} onClose={onClose} title={`Extracted Claims (${claims.length})`}>
      <div className="flex flex-col space-y-3">
        {claims.length === 0 ? (
          <p className="text-neutral-500 text-sm text-center py-8">No claims extracted yet.</p>
        ) : (
          claims.map((claim) => {
            const claimText = claim.text || claim.statement || '';
            const rawConf = claim.confidence_score ?? claim.confidence ?? 0;
            const pct = rawConf > 1 ? rawConf : rawConf * 100;
            return (
              <div key={claim.id} className="border border-neutral-200 rounded-lg p-4 bg-white shadow-sm flex items-start justify-between">
                <div className="pr-4">
                  <p className="text-sm font-medium text-neutral-900">{claimText}</p>
                  <p className="text-xs text-neutral-500 mt-1">Confidence: {pct.toFixed(1)}%</p>
                </div>
                <Badge variant={claim.status === 'verified' ? 'default' : claim.status === 'contradicted' ? 'destructive' : 'secondary'} 
                       className={claim.status === 'verified' ? 'bg-green-100 text-green-800 hover:bg-green-100' : ''}>
                  {claim.status}
                </Badge>
              </div>
            );
          })
        )}
      </div>
    </BaseModal>
  );
}

export function ContradictionsModal({ isOpen, onClose, claims }: { isOpen: boolean; onClose: () => void; claims: Claim[] }) {
  const contradictions = claims.filter(c => c.status === 'contradicted');
  return (
    <BaseModal isOpen={isOpen} onClose={onClose} title="Detected Contradictions">
      <div className="flex flex-col space-y-4">
        {contradictions.length === 0 ? (
          <div className="text-center py-12 bg-white rounded-lg border border-neutral-200">
            <div className="mx-auto w-12 h-12 bg-green-50 rounded-full flex items-center justify-center mb-3">
              <div className="w-6 h-6 text-green-500 font-bold">✓</div>
            </div>
            <p className="text-neutral-900 font-medium">No contradictions detected</p>
            <p className="text-neutral-500 text-sm mt-1">All extracted claims align properly.</p>
          </div>
        ) : (
          contradictions.map((claim) => (
            <div key={claim.id} className="border border-red-200 rounded-lg p-4 bg-red-50/50">
               <div className="flex items-start">
                  <div className="bg-red-100 p-2 rounded-full mr-3 flex-shrink-0">
                    <AlertTriangle className="w-4 h-4 text-red-600" />
                  </div>
                  <div>
                    <p className="text-sm font-medium text-red-900 leading-relaxed">{claim.text || claim.statement}</p>
                    <p className="text-xs text-red-700 font-semibold mt-2">Status: Contradicted</p>
                  </div>
               </div>
            </div>
          ))
        )}
      </div>
    </BaseModal>
  );
}
