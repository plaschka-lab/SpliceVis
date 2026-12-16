# RNA pairing networks

Choose **Open 2D view** beside **RNA elements** to open the network alongside Mol*. On narrow screens the network opens below the model. **Open network in a new tab** links back to the original structure while that tab is open.

Each circle represents a modelled nucleotide. Click it to focus Mol*. Drag from one base to another on the same RNA to select the modelled residues between them, in either direction. Drag the background to pan. The **Focus** menu zooms to a chain or selects an annotated region in both views. Hover over a base or a feature label for its description. Keyboard users can focus a chain’s first base, move with the left/right arrows and press Enter to select. Open the focus menu for features.

Coloured lines trace the backbone. Dashed backbone segments span unresolved polymer sequence positions. **Missing nt counts** shows their lengths. Grey and teal rungs represent reported FR3D base pairs within and between RNAs. Dashed rungs indicate a geometry other than cWW. Where the source reports no mapped base pairs, the map shows the deposited nucleotides and annotations.

## Comparing structures

The five human Bact structures share schematic coordinates for matching nucleotides. The activated yeast reference is 5GMK. Other entries use sequence-matched RNA landmarks and their own reported contacts. The layout fits straight ladders to stacked pairs, rounds hairpins closed by a reported base pair and favours straight runs for other unpaired stretches. Open stretches can bend slightly for clearance or retain their original route in crowded regions. Chain identities and colours follow the atlas assignments used for comparisons and Mol*. Where the contacts allow, the generator preserves the standalone snRNA fold, aligns adjacent stems across gaps and turns U5 loop I toward the other RNAs. Equal unpaired runs can occupy opposite positions in a stem without a rung. A single extra nucleotide can bulge out on the longer strand. Compact feature labels sit close to their residues and move as you zoom. **All feature labels** shows additional annotations. Distances on the diagram are schematic.

## Rebuilding

Install gemmi, Biopython, numpy, scipy and ViennaRNA in the build environment. From the public repository, run the following command after updating the atlas data. The local coordinate and FR3D cache can be reused between builds.

```sh
python tools/build_rna_networks.py --atlas data/structures.json --cache /path/to/cache --out web/rna-networks
```

With a local curation checkout, pass `--local /path/to/human_spliceosome_cryoem` to use its original mmCIF files and saved model-1 FR3D calls. Otherwise the generator downloads source files from RCSB PDB and RNA 3D Hub. The second layout stage also uses the standalone RNA drawings shipped in the atlas. It checks nucleotide clearance, backbone crossings and the complete contact list for each entry. Reviewed layouts in `tools/rna_layouts/reviewed.json` apply only when the deposited residue identities and contact list match their fingerprint. Coordinates for the two reference schematics are in `tools/rna_layouts/`. The feature descriptions come from the atlas. The U4 Brr2 note distinguishes human and budding-yeast loading and links to the structural evidence in the viewer.
