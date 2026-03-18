"""
CLI Video Factory — Generation automatique de videos IA par niche.

Usage:
    python cli.py --pipeline --niche cars      # pipeline contenu auto
    python cli.py --pipeline --niche cars --script mon_script.json  # script custom
    python cli.py --pipeline --niche cars --no-upload   # sans upload
    python cli.py --schedule --niche cars      # planifier execution quotidienne
    python cli.py --list-niches                # lister les niches disponibles
"""

import os
import sys
import logging
import argparse

import config


def run_content_pipeline(niche_name, upload=True, script_file=None):
    """Execute le pipeline de generation de contenu pour une niche."""
    from pipeline import run_pipeline

    print(f"\n{'='*60}")
    print(f"  Video Factory — Pipeline de contenu automatique")
    print(f"  Niche : {niche_name}")
    if script_file:
        print(f"  Script : {script_file}")
    print(f"  Upload : {'Oui' if upload else 'Non'}")
    print(f"{'='*60}\n")

    ctx = run_pipeline(
        niche_name=niche_name,
        upload=upload,
        progress_callback=lambda msg: print(f"  > {msg}"),
        script_file=script_file,
    )

    print(f"\n{'='*60}")
    if ctx.status == "done":
        print(f"  Pipeline terminee avec succes !")
        print(f"  Video : {ctx.assembled_video}")
        if ctx.upload_results:
            for platform, result in ctx.upload_results.items():
                print(f"  {platform}: {result.get('status', '?')}")
    else:
        print(f"  Pipeline echouee : {ctx.error}")
    print(f"{'='*60}\n")

    return ctx


def main():
    parser = argparse.ArgumentParser(
        description="Video Factory — Generation automatique de videos IA",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemples:
  python cli.py --pipeline --niche cars      Pipeline contenu auto
  python cli.py --pipeline --niche cars --script script.json   Script custom
  python cli.py --pipeline --niche cars --no-upload   Sans upload
  python cli.py --schedule --niche cars      Planifier quotidiennement
  python cli.py --list-niches                Lister les niches
        """,
    )
    parser.add_argument("--pipeline", action="store_true",
                        help="Executer le pipeline de generation de contenu")
    parser.add_argument("--niche", type=str, default=None,
                        help="Nom de la niche (ex: cars)")
    parser.add_argument("--script", type=str, default=None,
                        help="Fichier JSON contenant le script (bypass le LLM)")
    parser.add_argument("--no-upload", action="store_true",
                        help="Desactiver l'upload lors du pipeline")
    parser.add_argument("--schedule", action="store_true",
                        help="Planifier l'execution quotidienne du pipeline")
    parser.add_argument("--list-niches", action="store_true",
                        help="Lister les niches disponibles")

    args = parser.parse_args()

    # Configurer le logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    # -- Commandes --

    if args.list_niches:
        from pipeline.niche_config import list_niches
        niches = list_niches()
        if niches:
            print("Niches disponibles :")
            for n in niches:
                print(f"  - {n}")
        else:
            print("Aucune niche trouvee dans niches/")
        sys.exit(0)

    if args.schedule:
        if not args.niche:
            print("[Erreur] --schedule necessite --niche <nom>")
            sys.exit(1)
        from pipeline.scheduler import create_schedule
        success = create_schedule(args.niche)
        sys.exit(0 if success else 1)

    if args.pipeline:
        if not args.niche:
            print("[Erreur] --pipeline necessite --niche <nom>")
            sys.exit(1)
        ctx = run_content_pipeline(args.niche, upload=not args.no_upload, script_file=args.script)
        sys.exit(0 if ctx.status == "done" else 1)

    # Aucune commande specifiee
    parser.print_help()
    sys.exit(1)


if __name__ == "__main__":
    main()
