// Public API of the profile feature (FR-01). Routes import only from here.
export { ProfileSetup } from "./components/organisms/ProfileSetup";
export { getDocuments, getGoals } from "./api/profile.queries";
export type { Document, DocType, Goals } from "./types/profile.types";
