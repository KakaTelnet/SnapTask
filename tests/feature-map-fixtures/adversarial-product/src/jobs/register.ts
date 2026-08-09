type Job = () => void;
const registrations: Record<string, Job> = {};

// FM-ADV-DYNAMIC-JOB
export function registerConfiguredJobs(names: string[], resolver: (name: string) => Job): void {
  for (const name of names) registrations[`nightly:${name}`] = resolver(name);
}
