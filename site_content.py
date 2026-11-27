"""Editable content of the personal website (HTML allowed).

Run `python3 build.py` after any change; the finished site is written to docs/.
Publications come from the LaTeX list used for the CV, and research topics, teaching
and code are shared with the QuSML group site (www_QuSML/content.py), so they are
edited there once and appear on both sites.
"""
import sys
from pathlib import Path

GROUP_DIR = Path(__file__).resolve().parent.parent / "WWW_UJ_ZOA_materials" / "www_QuSML"
sys.path.insert(0, str(GROUP_DIR))
import content as group  # noqa: E402  (the QuSML site content.py)

SITE_URL = "https://marcinplodzien.github.io/"
GROUP_URL = "https://chaos.if.uj.edu.pl/marcinplodzien/"
GH = "https://github.com/MarcinPlodzien/"

NAME = "Marcin Płodzień"
TAGLINE = "Quantum many-body physics · Quantum simulators · Quantum information · Quantum machine learning"
POSITION = ("Assistant Professor, <a href='https://ift.uj.edu.pl/en_GB/'>Institute of Theoretical Physics</a>, "
            "<a href='https://en.uj.edu.pl/'>Jagiellonian University in Kraków</a>")
PHOTO = "assets/img/profile.jpg"
EMAIL = "marcin.plodzien@uj.edu.pl"
CV_PDF = "assets/pdf/Marcin_Plodzien_CV.pdf"

# top navigation: (label, file)
NAV = [
    ("about", "index.html"),
    ("research", "research.html"),
    ("publications", "publications.html"),
    ("teaching", "teaching.html"),
    ("code", "code.html"),
    ("cv", CV_PDF),
]

# (label, url, icon key in build.ICONS)
LINKS = [
    ("Google Scholar", "https://scholar.google.com/citations?user=eC9nCmgAAAAJ&hl=en", "scholar"),
    ("arXiv", "https://arxiv.org/search/?searchtype=author&query=P%C5%82odzie%C5%84%2C+M", "arxiv"),
    ("ORCID", "https://orcid.org/0000-0002-0835-1644", "orcid"),
    ("GitHub", "https://github.com/MarcinPlodzien", "github"),
    ("LinkedIn", "https://www.linkedin.com/in/marcin-plodzien/", "linkedin"),
    ("E-mail", "mailto:" + EMAIL, "mail"),
]

BIO = f"""
<p>I am a theoretical physicist working on many-body quantum systems, quantum information theory
and machine learning. Since October 2026 I am an Assistant Professor at the Jagiellonian University
in Kraków, Poland, where I lead the <a href="{GROUP_URL}">Quantum Systems and Machine Learning group
(QuSML)</a>. My research interests include:</p>
<ul class="interests">
<li>generation, certification and dynamics of entanglement and many-body Bell correlations</li>
<li>quantum metrology and quantum-enhanced sensing</li>
<li>quantum simulators: ultracold atoms in optical lattices, Rydberg atom arrays, superconducting circuits</li>
<li>open quantum systems and non-equilibrium many-body dynamics</li>
<li>deep learning for quantum many-body physics</li>
<li>quantum machine learning and quantum reservoir computing</li>
</ul>

"""

QOT = "<a href='https://www.icfo.eu/research-group/11/qot/home/'>Quantum Optics Theory group</a>"
# (years, html); shown in two columns under the bio
EMPLOYMENT = [
    ("2026 –", "Assistant Professor, Institute of Theoretical Physics, Jagiellonian University in Kraków, Poland; "
     f"leader of the <a href='{GROUP_URL}'>QuSML group</a>"),
    ("2026 –", f"Visiting Researcher, <a href='https://www.icfo.eu/'>ICFO</a>, Barcelona, {QOT}"),
    ("2025 – 2026", "Senior Quantum Machine Learning Researcher, "
     "<a href='https://qilimanjaro.tech/'>Qilimanjaro Quantum Tech</a>, Barcelona"),
    ("2021 – 2026", f"Research Fellow and NAWA Bekker Fellow, ICFO, Barcelona, {QOT} of Maciej Lewenstein"),
    ("2017 – 2022", "Postdoctoral Researcher, Institute of Physics, Polish Academy of Sciences, Warsaw"),
    ("2015 – 2017", "Postdoctoral Researcher, Eindhoven University of Technology (TU/e), group of "
     "<a href='https://www.tue.nl/en/research/researchers/servaas-kokkelmans'>Servaas Kokkelmans</a>"),
    ("2014 – 2015", "Postdoctoral Researcher, Jagiellonian University in Kraków, group of "
     "<a href='https://chaos.if.uj.edu.pl/~kuba/'>Jakub Zakrzewski</a>"),
]
EDUCATION = [
    ("2021", "Postgraduate Degree in Deep Neural Networks, Warsaw University of Technology"),
    ("2014", "PhD in Physics, Jagiellonian University in Kraków, supervisor "
     "<a href='https://chaos.if.uj.edu.pl/~sacha/'>Krzysztof Sacha</a>"),
    ("2010", "MSc in Theoretical Physics (with distinction), Jagiellonian University in Kraków"),
]

# Outside physics (shown at the bottom of the home page)
HOBBIES = """
<p>Away from the desk I train martial arts: I hold a 3rd dan black belt in aikido and a black belt in
Brazilian jiu-jitsu, and I lift weights. I play the guitar, and I walk long-distance trails, among them the
Camino Francés, the main route of the Camino de Santiago.</p>
"""

# Home page research cards: (title, illustration key in build.ART, short text, target on the research page:
# a pillar or topic title from the group site's PILLARS / RESEARCH)
RESEARCH_OVERVIEW = [
    ("Many-Body Quantum Physics", "chain",
     "Interacting quantum matter in spin chains and lattice models: disorder and Anderson localization, "
     "topological phases, thermalization and string breaking.",
     "Correlated and Disordered Quantum Matter"),
    ("Quantum Simulators", "lattice",
     "Ultracold atoms in optical lattices, Rydberg atom arrays and superconducting circuits as controllable "
     "platforms for many-body physics, and protocols to prepare and read out non-classical states on them.",
     "Quantum Simulators: Rydberg Platforms and Topological Matter"),
    ("Open Quantum Systems", "open",
     "Decoherence and dissipation in many-body systems, qubits as probes of their environment, "
     "non-Hermitian topological states, and Lindbladians learned from data.",
     "Open Quantum Systems and Non-Equilibrium Dynamics"),
    ("Entanglement and Bell Correlations", "bloch",
     "Generation, certification and dynamics of multipartite entanglement and many-body Bell correlations, "
     "from graph states to interacting spin chains.",
     "Entanglement and Bell Correlations"),
    ("Quantum Metrology", "metro",
     "Spin-squeezed and GHZ states for sensing beyond the standard quantum limit, the flow and protection "
     "of quantum Fisher information, and quantum thermometry.",
     "Quantum Metrology and Sensing"),
    ("Deep Learning for Quantum Physics and Quantum Machine Learning", "network",
     "Neural networks for quantum state tomography, Hamiltonian and Lindbladian learning and phases of "
     "matter; quantum reservoir computing, quantum extreme learning machines and quantum generative models.",
     "Machine Learning and Quantum Systems"),
]

# Wide card under the research grid (title, text, link); also shown at the end of the research page
SONIFICATION = ("Sonification of quantum processes",
    "Together with Juliette Tudoce, Maciej Lewenstein and Reiko Yamada at ICFO, I turn the entanglement dynamics "
    "of many-qubit systems into sound, so that the build-up and spreading of quantum correlations can be heard. "
    "The work is published in "
    "<a href='https://doi.org/10.1140/epjs/s11734-026-02592-5'>Eur. Phys. J. Spec. Top. (2026)</a>.",
    "https://doi.org/10.1140/epjs/s11734-026-02592-5")

# News on the home page, newest first: (date, html)
NEWS = [
    ("2026.10", "I started as Assistant Professor at the "
     "<a href='https://ift.uj.edu.pl/en_GB/'>Institute of Theoretical Physics</a>, Jagiellonian University in Kraków, "
     f"and started the <a href='{GROUP_URL}'>QuSML group</a>. Students interested in a thesis are welcome to "
     f"<a href='{GROUP_URL}join.html'>get in touch</a>."),
    ("2026.10", "Two new courses start this winter semester: "
     "<a href='https://marcinplodzien.github.io/deep-learning-for-classical-and-quantum-physics/'>Deep Learning in "
     "Classical and Quantum Physics</a> (Master's) and "
     "<a href='https://marcinplodzien.github.io/deep-learning-for-scientific-discovery/'>Deep Learning for Scientific "
     "Discovery</a> (doctoral school)."),
]

# Selected papers on the home page: labels from the LaTeX publication list ([A43], [B1], ...)
SELECTED = ["A48", "A43", "A39", "A34", "A16", "B1"]

# Publications page: buttons to the full lists, (name as in LINKS, description)
PUBLICATIONS_TEXT = "My complete and current list of papers, with citations and preprints, is on these sites."
PUBLICATION_LINKS = [
    ("Google Scholar", "All papers with citations"),
    ("arXiv", "All preprints, free to read"),
    ("ORCID", "Verified publication record"),
    ("GitHub", "Code that accompanies the papers"),
]

# Books: cover image and extra line, keyed by text in the title
BOOK_COVERS = {
    "Machine Learning in Quantum Sciences": "assets/img/book_cover_ml_quantum_sciences.jpg",
    "Deep Learning in Classical and Quantum Physics": "assets/img/book_cover_deep_learning_notes.png",
}

# Teaching page: shared with the group site
TEACHING_CURRENT = group.TEACHING_CURRENT
TEACHING_PAST = group.TEACHING_PAST
FLYERS = group.FLYERS
LEARNING_FEATURED = group.LEARNING_FEATURED   # lecture notes / tutorial websites with logos

# Research page: shared with the group site
RESEARCH = group.RESEARCH
PILLARS = group.PILLARS
METHODS = group.METHODS

# Code page: (repository, logo or None, description) for the featured software; the rest from group.CODE
SOFTWARE = [
    ("SmoQ.jl", "assets/img/smoq_logo.jpg",
     "Matrix-free simulation of pure and mixed qubit states in Julia, for closed and open systems: Hamiltonian "
     "evolution, noisy circuits, Lindblad dynamics, quantum Fisher information, classical shadows and variational "
     "algorithms, each routine checked against dense reference implementations."),
    ("SmoQ.jax", "assets/img/smoq_jax_logo.jpg",
     "The JAX engine of the quantum many-body simulation lectures: the state of N qubits is a rank-N tensor and every "
     "operator is applied by one einsum contraction, so whole simulations compile, batch and differentiate on CPU or GPU."),
    ("FastObservables.jl", None,
     "Fast bitwise operators for matrix-free expectation values of local and two-body observables."),
]
CODE = group.CODE
