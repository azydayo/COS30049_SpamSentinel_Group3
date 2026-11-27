// Insights page: how well the active model does on each data source, the list of model versions (admins can switch), and
// calibration of the review band from a labelled sample.
import { useMetrics, useModel, useModels } from '../api/hooks'
import { useAuth } from '../auth/AuthProvider'
import { SourceDotPlot } from '../components/charts/SourceDotPlot'
import { Calibration } from '../components/insights/Calibration'
import { ModelVersions } from '../components/insights/ModelVersions'
import styles from '../components/insights/Insights.module.css'

export default function Insights() {
  const { user } = useAuth()
  const model = useModel()
  const models = useModels()
  const metrics = useMetrics()
  const active = models.data?.find((m) => m.active)

  return (
    <>
      <h1>Insights</h1>
      <p className={styles.lead}>See how well the model works on each community it was tested on, choose which model version is live, and fit the review band to your own accounts.</p>
      <div className={styles.stack}>
        <section className={styles.card} aria-labelledby="active-title">
          <h2 id="active-title">Active model</h2>
          {(metrics.isLoading || models.isLoading) && <p role="status">Loading the model scores...</p>}
          {metrics.isError && <div className={styles.alert} role="alert">Could not load the model scores. {metrics.error.detail} Reload the page to try again.</div>}
          {metrics.data && (
            <>
              <p className={styles.facts}>
                <span>Version <strong>{metrics.data.version}</strong></span>
                {active && <span>Model <strong>{active.model_name}</strong></span>}
                {active && <span><strong>{active.n_features}</strong> features</span>}
              </p>
              <SourceDotPlot scores={metrics.data.scores} />
              <p className={styles.note}>
                Unseen-source scores come from the promotion check, which uses the deployed model&apos;s {active ? `${active.n_features} ` : ''}features. The A2 report&apos;s 0.593 for unseen
                Honeypot came from a run that trained on 50 features, 12 of which Honeypot lacks.
              </p>
            </>
          )}
        </section>

        {models.isError && <div className={styles.alert} role="alert">Could not load the model versions. {models.error.detail} Reload the page to try again.</div>}
        {models.data && <ModelVersions versions={models.data} isAdmin={user?.isAdmin ?? false} />}

        {model.isError && <div className={styles.alert} role="alert">Could not load the model description, so calibration is unavailable. {model.error.detail} Reload the page to try again.</div>}
        {model.data && <Calibration features={model.data.features} />}
      </div>
    </>
  )
}
