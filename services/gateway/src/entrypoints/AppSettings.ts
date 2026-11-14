/** What the process hands to the application: its environment and where log lines go. */
export interface AppSettings {
  readonly environment: Readonly<Record<string, string | undefined>>;
  readonly writeLog: (line: string) => void;
}
