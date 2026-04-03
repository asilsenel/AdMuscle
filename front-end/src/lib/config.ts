const placeholderPatterns = [
  "your-project.supabase.co",
  "your_supabase_anon_key",
];

const required = (name: string, value: string | undefined): string => {
  if (!value) {
    throw new Error(`Missing required frontend environment variable: ${name}`);
  }
  return value;
};

const isPlaceholderValue = (value: string) => placeholderPatterns.some((pattern) => value.includes(pattern));

const supabaseUrl = required("VITE_SUPABASE_URL", import.meta.env.VITE_SUPABASE_URL);
const supabaseAnonKey = required("VITE_SUPABASE_ANON_KEY", import.meta.env.VITE_SUPABASE_ANON_KEY);

export const configIssues = [
  ...(isPlaceholderValue(supabaseUrl) ? ["VITE_SUPABASE_URL is still using the placeholder value."] : []),
  ...(isPlaceholderValue(supabaseAnonKey) ? ["VITE_SUPABASE_ANON_KEY is still using the placeholder value."] : []),
];

export const config = {
  apiBaseUrl: (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000").replace(/\/$/, ""),
  supabaseUrl,
  supabaseAnonKey,
  frontendBaseUrl: window.location.origin.replace(/\/$/, ""),
};
