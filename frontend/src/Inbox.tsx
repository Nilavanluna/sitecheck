import { useState, type FormEvent } from 'react'

const SAMPLES = [
  ['Foreman', 'Rain forecast Tuesday, can we push Ashgrove to Thursday?'],
  ['Yard', 'Put Tipper 3 on Station Street instead of Tipper 1'],
  ['Foreman', 'Use Roller 2 on Canal Road, Roller 1 is leaking oil'],
  ['Workshop', "Tipper 3 is gone in for repair, won't be back till Friday"],
  ['Office', 'Can you sort the lads for the Murphy job whenever suits'],
] as const

export function Inbox({ busy, onSend }: { busy: boolean; onSend: (text: string) => void }) {
  const [text, setText] = useState('')

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (text.trim()) onSend(text.trim())
  }

  return (
    <section aria-labelledby="inbox-title">
      <h2 id="inbox-title">Messages from site</h2>
      <ul id="list">
        {SAMPLES.map(([from, message]) => (
          <li key={message}>
            <button disabled={busy} onClick={() => onSend(message)}>
              <b>{from}</b>
              {message}
            </button>
          </li>
        ))}
      </ul>
      <form onSubmit={submit}>
        <label htmlFor="message">Or write your own</label>
        <textarea
          id="message"
          rows={2}
          maxLength={500}
          placeholder="Move Canal Road to Friday"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button disabled={busy || !text.trim()}>Check message</button>
      </form>
    </section>
  )
}
