# GCP Setup (one-time)

Run these in Cloud Shell or a terminal with `gcloud` installed. Replace the first four values.

```bash
PROJECT_ID="your-project-id"
REGION="asia-south1"                       # Mumbai, closest to users in India
GITHUB_REPO="your-github-username/voiceops"
gcloud config set project "$PROJECT_ID"
PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
```

## 1. Enable APIs
```bash
gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com aiplatform.googleapis.com iamcredentials.googleapis.com
```

## 2. Runtime service account (what the app runs as)
```bash
gcloud iam service-accounts create voiceops-runtime --display-name="VoiceOps runtime"
RUNTIME_SA="voiceops-runtime@$PROJECT_ID.iam.gserviceaccount.com"
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:$RUNTIME_SA" --role="roles/aiplatform.user"
```

## 3. Deployer service account (what GitHub Actions uses)
```bash
gcloud iam service-accounts create voiceops-deployer --display-name="VoiceOps deployer"
DEPLOY_SA="voiceops-deployer@$PROJECT_ID.iam.gserviceaccount.com"
for ROLE in roles/run.admin roles/cloudbuild.builds.editor roles/artifactregistry.admin \
            roles/storage.admin roles/serviceusage.serviceUsageConsumer; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" \
    --member="serviceAccount:$DEPLOY_SA" --role="$ROLE"
done
# Allow the deployer to deploy services that run as the runtime account
gcloud iam service-accounts add-iam-policy-binding "$RUNTIME_SA" \
  --member="serviceAccount:$DEPLOY_SA" --role="roles/iam.serviceAccountUser"
# Cloud Build (source deploys) builds with the default compute account
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:$PROJECT_NUMBER-compute@developer.gserviceaccount.com" \
  --role="roles/run.builder"
```

## 4. Keyless login from GitHub (Workload Identity Federation)
Only workflows from **your** repository can use the deployer account. No JSON keys are created.
```bash
gcloud iam workload-identity-pools create github --location=global \
  --display-name="GitHub Actions"
gcloud iam workload-identity-pools providers create-oidc github-provider \
  --location=global --workload-identity-pool=github \
  --issuer-uri="https://token.actions.githubusercontent.com" \
  --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository" \
  --attribute-condition="assertion.repository=='$GITHUB_REPO'"
gcloud iam service-accounts add-iam-policy-binding "$DEPLOY_SA" \
  --role="roles/iam.workloadIdentityUser" \
  --member="principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/github/attribute.repository/$GITHUB_REPO"

echo "GCP_WIF_PROVIDER=projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/github/providers/github-provider"
```

## 5. GitHub repository variables
GitHub → repo → Settings → Secrets and variables → Actions → **Variables** tab.
These are not secret (no keys), so Variables are fine:

| Name | Value |
|------|-------|
| `GCP_PROJECT_ID` | your project ID |
| `GCP_REGION` | `asia-south1` |
| `GCP_WIF_PROVIDER` | printed by step 4 |
| `GCP_DEPLOY_SA` | `voiceops-deployer@PROJECT_ID.iam.gserviceaccount.com` |
| `GCP_RUNTIME_SA` | `voiceops-runtime@PROJECT_ID.iam.gserviceaccount.com` |
| `GEMINI_MODEL` | optional, default `gemini-2.5-flash` |

## 6. First deploy
Push to `main` (or run the **Deploy to Cloud Run** workflow manually), approve the
`production` environment, and open the URL printed at the end of the job.

Manual deploy from your laptop (same result):
```bash
gcloud run deploy voiceops --source . --region "$REGION" \
  --service-account "$RUNTIME_SA" --allow-unauthenticated --max-instances 1 --memory 1Gi \
  --set-env-vars "GOOGLE_CLOUD_PROJECT=$PROJECT_ID,GOOGLE_CLOUD_LOCATION=global"
```

## 7. Local development with your GCP credits
```bash
gcloud auth application-default login
gcloud auth application-default set-quota-project "$PROJECT_ID"
```
Then set `GOOGLE_CLOUD_PROJECT` in `.env`. Your user account needs `roles/aiplatform.user`
(project Owners already have it).

## 8. Cost control
- `--max-instances 1` and Cloud Run scales to zero when idle.
- Set a **budget alert**: Billing → Budgets & alerts → create one at, e.g., ₹2,000.
- After the demo, remove public access:
  `gcloud run services remove-iam-policy-binding voiceops --region "$REGION" --member=allUsers --role=roles/run.invoker`

## Troubleshooting
| Symptom | Fix |
|---------|-----|
| `403 aiplatform.endpoints.predict` | Runtime SA is missing `roles/aiplatform.user` |
| Model not found | Try `GEMINI_MODEL=gemini-2.5-flash` and `GOOGLE_CLOUD_LOCATION=global`, or pick a model listed in Vertex AI Model Garden |
| Build fails with permission error | Re-run the `roles/run.builder` command in step 3 |
| Auth step fails in GitHub | Check `GITHUB_REPO` spelling (case-sensitive) in the WIF condition |
