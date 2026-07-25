// Copie para public/config.js e preencha com dados do Supabase:
// Dashboard → Project Settings → API → Project URL + anon public key
//
// NÃO use a service_role no browser. Ela ignora o RLS.
// Apagar o banco (se precisar) é feito pela API local (server.py),
// que lê SUPABASE_SERVICE_ROLE_KEY de supabase/.env.

window.SUPABASE_URL = "https://SEU_PROJETO.supabase.co";
window.SUPABASE_ANON_KEY = "sua_anon_key_publica";
