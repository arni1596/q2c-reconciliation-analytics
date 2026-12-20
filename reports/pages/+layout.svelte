<script>
  import '@evidence-dev/tailwind/fonts.css';
  import '../app.css';
  import { EvidenceDefaultLayout } from '@evidence-dev/core-components';
  export let data;
</script>

<EvidenceDefaultLayout {data} title="Quote-to-cash ledger" neverShowQueries={true}>
  <slot slot="content" />
</EvidenceDefaultLayout>
