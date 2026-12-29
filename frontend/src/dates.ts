// Plan dates are plain YYYY-MM-DD. Reading them as UTC keeps the weekday right in every time zone.
const format = (options: Intl.DateTimeFormatOptions) => {
  const formatter = new Intl.DateTimeFormat('en-IE', { ...options, timeZone: 'UTC' })
  return (day: string) => formatter.format(new Date(`${day}T00:00:00Z`))
}

export const weekday = format({ weekday: 'long' })
export const shortDate = format({ day: 'numeric', month: 'short' })
