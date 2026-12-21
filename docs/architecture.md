# System Architecture

Browser (Bootstrap 5 + Chart.js)
   |  HTTP
Django (views + templates + auth + i18n)
   |-- apps/accounts      users, roles, candidate profiles
   |-- apps/jobs          job announcements + applications
   |-- apps/cv_analysis   PDF upload, text extraction, skill matching
   |-- apps/interviews    interview sessions, questions, answers, chatbot
   |-- apps/reports       evaluations, final reports, charts
   |-- services/          pure-Python AI logic (ollama_client, cv_parser,
   |                      skill_extractor, question_generator, evaluator)
   |
   +--> MySQL (utf8mb4)
   +--> Ollama @ localhost:11434 (local LLM)
   +--> Sentence Transformers + spaCy (in-process, local)

Rule: views stay thin; all AI logic lives in services/ so it can be tested alone.
