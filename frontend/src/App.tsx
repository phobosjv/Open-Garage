/**
 * Cascarón inicial de la aplicación.
 *
 * Las pantallas reales (exploración, búsqueda, visor, administración) se
 * construyen en las épicas E8, E9 y E11. Este componente existe para que el
 * proyecto arranque y sirva de punto de anclaje del enrutado.
 */
export function App() {
  return (
    <main className="shell">
      <h1>Taller Docs</h1>
      <p>
        El repositorio está listo para arrancar. Las pantallas se construyen a
        partir de la épica E8.
      </p>
    </main>
  )
}
