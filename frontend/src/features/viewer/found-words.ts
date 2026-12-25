/** Una letra o un número. Lo demás separa las palabras. */
const CHARACTER = '[\\p{L}\\p{N}]'
const SIGNS = /[^\p{L}\p{N}]+/u
/** Lo que puede haber en medio de «5W-30», con un tope para no juntar palabras sueltas. */
const ANY_SIGNS = '[^\\p{L}\\p{N}]{1,20}'
/** Las tildes escritas aparte y los guiones que solo salen al partir una palabra. */
const INVISIBLE = /[\p{M}\u00ad]/gu

/** Sin mayúsculas ni tildes, y con las letras que van unidas, como «ﬁ», separadas. */
const plain = (text: string) => text.normalize('NFKD').replace(INVISIBLE, '').toLowerCase()

/** De qué letra del documento sale cada una de las que se comparan. */
interface Source {
  node: Text
  offset: number
}

/**
 * Dónde están esas palabras dentro de un elemento. No lo cambia: solo dice de dónde a dónde va cada una,
 * aunque el documento la tenga partida en trozos.
 */
export function findWords(root: Element, words: readonly string[]): Range[] {
  const pattern = patternOf(words)
  if (pattern === null) return []
  const { text, sources } = readText(root)
  return [...text.matchAll(pattern)].map(({ 0: found, index }) => {
    const [first, last] = [sources[index]!, sources[index + found.length - 1]!]
    const range = document.createRange()
    range.setStart(first.node, first.offset)
    range.setEnd(last.node, last.offset + 1)
    return range
  })
}

function patternOf(words: readonly string[]): RegExp | null {
  const forms = words
    .map((word) => plain(word).split(SIGNS).filter(Boolean).join(ANY_SIGNS))
    .filter(Boolean)
  if (forms.length === 0) return null
  return new RegExp(`(?<!${CHARACTER})(?:${forms.join('|')})(?!${CHARACTER})`, 'gu')
}

/** Todo el texto seguido, y de dónde sale cada letra. Los cambios de línea no salen de ninguna. */
function readText(root: Element): { text: string; sources: Source[] } {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT)
  const sources: Source[] = []
  let text = ''
  for (let node = walker.nextNode(); node !== null; node = walker.nextNode()) {
    if (node instanceof HTMLBRElement) text += '\n'
    if (!(node instanceof Text)) continue
    for (let offset = 0; offset < node.data.length; offset++) {
      for (const letter of plain(node.data[offset]!)) {
        sources[text.length] = { node, offset }
        text += letter
      }
    }
  }
  return { text, sources }
}
