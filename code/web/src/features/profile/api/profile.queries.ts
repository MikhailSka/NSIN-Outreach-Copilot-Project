import { apiUrl } from "@/shared/lib/api";

import type { DocType, Document, Goals } from "../types/profile.types";

interface DocumentResponseDto {
  id: string;
  filename: string;
  doc_type: DocType;
  format: string;
  is_active: boolean;
  parsed_at: string;
  text_length: number;
}

interface GoalsResponseDto {
  id: string;
  target_roles: string[];
  avoid_roles: string[];
  priorities: string[];
  deal_breakers: string[];
  allow_strategic_exceptions: boolean;
  notes: string | null;
  updated_at: string;
}

function mapDocument(dto: DocumentResponseDto): Document {
  return {
    id: dto.id,
    filename: dto.filename,
    docType: dto.doc_type,
    format: dto.format,
    isActive: dto.is_active,
    parsedAt: dto.parsed_at,
    textLength: dto.text_length,
  };
}

/** Server-side read of every uploaded grounding document (CV, cover letter, other). */
export async function getDocuments(): Promise<Document[]> {
  const res = await fetch(apiUrl("/documents"), { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Failed to load documents (${res.status})`);
  }
  const dtos = (await res.json()) as DocumentResponseDto[];
  return dtos.map(mapDocument);
}

/** Server-side read of the user's goals. The backend returns empty defaults if unset. */
export async function getGoals(): Promise<Goals> {
  const res = await fetch(apiUrl("/goals"), { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Failed to load goals (${res.status})`);
  }
  const dto = (await res.json()) as GoalsResponseDto;
  return {
    id: dto.id,
    targetRoles: dto.target_roles,
    avoidRoles: dto.avoid_roles,
    priorities: dto.priorities,
    dealBreakers: dto.deal_breakers,
    allowStrategicExceptions: dto.allow_strategic_exceptions,
    notes: dto.notes,
    updatedAt: dto.updated_at,
  };
}
