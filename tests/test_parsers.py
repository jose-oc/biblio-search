from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from biblio_search import absys, ebiblio  # noqa: E402


class TestEbiblioParser(unittest.TestCase):
    def test_parses_available_and_reserved_items(self) -> None:
        sample = """
        <div>2 resultados</div>
        <article class="view-details">
          <a href="/resources/abc123"><h3 class="details-content__title beta">Dune</h3></a>
          <span itemprop="author"><span itemprop="name">Frank Herbert</span></span>
          <section class="media transactions">
            <div class="medium transaction">
              <h4 class="epub delta transaction__title"><span>EPUB</span></h4>
              <div class="availability">Varios ejemplares disponibles</div>
              <form action="/media/123/loans_confirmation" method="get"></form>
            </div>
          </section>
        </article>
        <article class="view-details">
          <a href="/resources/def456"><h3 class="details-content__title beta">El Mesías de Dune</h3></a>
          <span itemprop="author"><span itemprop="name">Frank Herbert</span></span>
          <section class="media transactions">
            <div class="medium transaction">
              <h4 class="audio delta transaction__title"><span>AUDIO</span></h4>
              <p class="next-availability">Próximo ejemplar disponible el 9 ene 2027</p>
              <form action="/bookings?_resource_id=def456" method="post"></form>
            </div>
          </section>
        </article>
        """
        total, results = ebiblio.parse_search_html(sample, limit=5)
        self.assertEqual(total, 2)
        self.assertEqual(len(results), 2)

        first = results[0]
        self.assertEqual(first.title, "Dune")
        self.assertEqual(first.authors, ["Frank Herbert"])
        self.assertTrue(first.available)
        self.assertEqual(first.url, "https://andalucia.ebiblio.es/resources/abc123")
        self.assertEqual(first.copies[0].format, "EPUB")

        second = results[1]
        self.assertEqual(second.title, "El Mesías de Dune")
        self.assertFalse(second.available)
        self.assertEqual(second.copies[0].format, "AUDIO")


class TestAbsysParser(unittest.TestCase):
    def test_parses_search_unit_and_copies(self) -> None:
        search_html = """
        <li class="c-docs_unit m-docs_unit">
          <a href="/cultura/absys/abnopac/abnetcl.cgi/OSESS/NT3?ACC=165&amp;DOC=1">Ver</a>
          <span class="c-docs_title m-docs_title">Don Quijote de la Mancha / </span>
          <span class="js-TITN">1037875</span>
          <span class="js-FEPU">2005</span>
          <span class="js-T020a">84-316-7396-6</span>
          <span class="js-T1XX">Cervantes Saavedra, Miguel de.</span>
        </li>
        """
        parsed = absys.parse_search_html(search_html, scope_key="prados", limit=5)
        self.assertEqual(len(parsed), 1)
        book, _ = parsed[0]
        self.assertEqual(book.title, "Don Quijote de la Mancha")
        self.assertEqual(book.authors, ["Cervantes Saavedra, Miguel de"])
        self.assertEqual(book.year, "2005")
        self.assertEqual(book.isbn, "84-316-7396-6")
        self.assertEqual(
            book.url,
            "https://www.juntadeandalucia.es/cultura/absys/abnopac/abnetcl.cgi?TITN=1037875",
        )

        detail_html = """
        <button aria-controls="copias_table716" title="Ver ejemplares BPM Emilio Prados">BPM Emilio Prados</button>
        <section id="copias_table716">
          <table>
            <tbody>
              <tr data-disp="Disponible">
                <td><span class="copias_label">Localización</span><span>Sala General</span></td>
                <td><span class="copias_label">Tipo</span><span>Prestable Libros</span></td>
                <td><span class="copias_label">Signatura</span><span>N CER qui</span></td>
                <td><span class="copias_label">Vol.</span><span></span></td>
                <td><span class="copias_label">Disponibilidad</span><span>Disponible</span></td>
              </tr>
              <tr data-disp="Prestado">
                <td><span class="copias_label">Localización</span><span>Infantil</span></td>
                <td><span class="copias_label">Tipo</span><span>Prestable Libros</span></td>
                <td><span class="copias_label">Signatura</span><span>I CER qui</span></td>
                <td><span class="copias_label">Vol.</span><span></span></td>
                <td><span class="copias_label">Disponibilidad</span><span>Prestado</span></td>
              </tr>
            </tbody>
          </table>
        </section>
        """
        copies = absys.parse_copies_html(detail_html, branch_id="716")
        self.assertEqual(len(copies), 2)
        self.assertTrue(copies[0].available)
        self.assertEqual(copies[0].call_number, "N CER qui")
        self.assertFalse(copies[1].available)

    def test_parses_single_result_detail_page(self) -> None:
        single_html = """
        <span class="js-TITN">2507920</span>
        <span class="js-FEPU">2010</span>
        <span class="js-ntitl">El nombre del viento </span>
        <span class="js-T1XX">Rothfuss, Patrick.</span>
        <span class="js-T020a">978-84-01-33720-8</span>
        <button aria-controls="copias_table716" title="Ver ejemplares BPM Emilio Prados">BPM Emilio Prados</button>
        <section id="copias_table716">
          <table><tbody>
            <tr data-disp="Disponible">
              <td><span class="copias_label">Localización</span><span>Sala General</span></td>
              <td><span class="copias_label">Tipo</span><span>Prestable Libros</span></td>
              <td><span class="copias_label">Signatura</span><span>N ROT nom</span></td>
              <td><span class="copias_label">Vol.</span><span></span></td>
              <td><span class="copias_label">Disponibilidad</span><span>Disponible</span></td>
            </tr>
          </tbody></table>
        </section>
        """
        book = absys.parse_single_detail_html(single_html, scope_key="prados", branch_id="716")
        self.assertIsNotNone(book)
        assert book is not None
        self.assertEqual(book.title, "El nombre del viento")
        self.assertEqual(book.authors, ["Rothfuss, Patrick"])
        self.assertTrue(book.available)
        self.assertEqual(book.copies[0].call_number, "N ROT nom")


if __name__ == "__main__":
    unittest.main()
