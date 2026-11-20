import { SyntheticEvent, useState } from 'react';

interface LoginScreenProps {
  readonly error: string | null;
  readonly busy: boolean;
  readonly onSubmit: (username: string, password: string) => Promise<void>;
}

export function LoginScreen({ error, busy, onSubmit }: LoginScreenProps) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');

  const submit = (event: SyntheticEvent<HTMLFormElement>): void => {
    event.preventDefault();
    void onSubmit(username, password);
  };

  return (
    <main className="login">
      <form data-testid="login-form" onSubmit={submit}>
        <h1>Trader Assistant</h1>
        <label>
          User name
          <input
            data-testid="login-username"
            autoComplete="username"
            value={username}
            maxLength={64}
            onChange={(event) => {
              setUsername(event.target.value);
            }}
          />
        </label>
        <label>
          Password
          <input
            data-testid="login-password"
            type="password"
            autoComplete="current-password"
            value={password}
            maxLength={256}
            onChange={(event) => {
              setPassword(event.target.value);
            }}
          />
        </label>
        <button data-testid="login-submit" type="submit" disabled={busy}>
          Log in
        </button>
        {error !== null && (
          <p className="error" role="alert" data-testid="login-error">
            {error}
          </p>
        )}
      </form>
    </main>
  );
}
