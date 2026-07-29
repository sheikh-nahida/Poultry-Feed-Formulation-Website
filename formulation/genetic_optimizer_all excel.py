import random
import numpy as np

from .models import (
    Ingredient,
    NutrientRequirement,
    FeedFormula,
    FeedFormulaItem
)


# =========================================================
# GENETIC FEED OPTIMIZER
# =========================================================

def genetic_feed_optimizer(
    animal_type,
    life_stage,
    population_size=300,
    generations=500,
    elite_size=20,
    mutation_rate=0.15,
    penalty_factor=100000
):

    print("\n" + "=" * 70)
    print("SMART GENETIC FEED OPTIMIZER")
    print("=" * 70)

    # =====================================================
    # LOAD NUTRIENT REQUIREMENT
    # =====================================================

    req = NutrientRequirement.objects.filter(
        animal_type__iexact=animal_type,
        life_stage__iexact=life_stage
    ).first()

    if not req:
        return {
            "success": False,
            "error": "Nutrient requirements not found"
        }

    print(f"Animal Type : {animal_type}")
    print(f"Life Stage  : {life_stage}")

    # =====================================================
    # ALL NUTRIENTS FROM YOUR DATASET
    # =====================================================
    #
    # These correspond to your nutrient_constraints.xlsx
    #
    # protein
    # energy
    # crude_fiber
    # ether_extract
    # salt
    # calcium
    # phosphorus
    # a_phosphorus
    # lysine
    # methionine
    # methionine_cystine
    # threonine
    # arginine
    # leucine
    # tryptophan
    # linoleic
    # choline
    # sodium
    # chloride
    # =====================================================

    nutrient_keys = [
        "protein",
        "energy",
        "crude_fiber",
        "ether_extract",
        "salt",
        "calcium",
        "phosphorus",
        "a_phosphorus",
        "lysine",
        "methionine",
        "methionine_cystine",
        "threonine",
        "arginine",
        "leucine",
        "tryptophan",
        "linoleic",
        "choline",
        "sodium",
        "chloride",
    ]

    # =====================================================
    # LOAD INGREDIENTS FROM DATABASE
    # =====================================================
    #
    # IMPORTANT:
    # There is NO hard-coded ingredient list here.
    #
    # Excel -> import_ingredients -> Ingredient table
    # -> GA automatically sees the ingredients.
    # =====================================================

    ingredients = list(
        Ingredient.objects.filter(
            cost__gt=0
        ).order_by("id")
    )

    if not ingredients:
        return {
            "success": False,
            "error": "No valid ingredients found"
        }

    n = len(ingredients)

    print(f"\nIngredients Loaded: {n}")

    # =====================================================
    # READ MIN/MAX INCLUSION FROM DATABASE
    # =====================================================

    mins = np.zeros(n, dtype=float)
    maxs = np.zeros(n, dtype=float)

    for i, ing in enumerate(ingredients):

        min_value = getattr(
            ing,
            "min_inclusion",
            0
        )

        max_value = getattr(
            ing,
            "max_inclusion",
            100
        )

        try:
            if min_value is None:
                min_value = 0.0
            else:
                min_value = float(min_value)
        except (TypeError, ValueError):
            min_value = 0.0

        try:
            if max_value is None:
                max_value = 100.0  
            else:
                max_value = float(max_value)
        except (TypeError, ValueError):
            max_value = 100.0

        # Safety
        min_value = max(0.0, min_value)
        max_value = max(0.0, max_value)

        # Maximum cannot be below minimum
        if max_value < min_value:
            max_value = min_value

        # No ingredient can exceed 100%
        max_value = min(max_value, 100.0)

        mins[i] = min_value
        maxs[i] = max_value

    # =====================================================
    # PRINT INGREDIENT LIMITS
    # =====================================================

    print("\nIngredient limits from Excel/database:")

    for i, ing in enumerate(ingredients):

        print(
            f"{ing.name:35s} "
            f"MIN={mins[i]:7.3f}% "
            f"MAX={maxs[i]:7.3f}% "
            f"COST={float(ing.cost):8.2f}"
        )

    # =====================================================
    # CHECK WHETHER 100% FORMULA IS POSSIBLE
    # =====================================================

    min_total = mins.sum()
    max_total = maxs.sum()

    print("\nInclusion feasibility check:")
    print(f"Minimum possible total = {min_total:.4f}%")
    print(f"Maximum possible total = {max_total:.4f}%")

    if min_total > 100.0001:

        return {
            "success": False,
            "error": (
                "No feasible formulation is possible because "
                f"minimum ingredient inclusions total "
                f"{min_total:.2f}% which is greater than 100%."
            )
        }

    if max_total < 99.9999:

        return {
            "success": False,
            "error": (
                "No feasible formulation is possible because "
                f"maximum ingredient inclusions total "
                f"{max_total:.2f}% which is less than 100%."
            )
        }

    # =====================================================
    # BOUNDED REPAIR FUNCTION
    # =====================================================
    #
    # Keeps:
    #
    # min_i <= inclusion_i <= max_i
    #
    # AND
    #
    # sum(inclusion_i) = 100
    #
    # =====================================================

    def repair(ch):

        ch = np.asarray(ch, dtype=float).copy()

        # Remove invalid values
        ch = np.nan_to_num(
            ch,
            nan=0.0,
            posinf=100.0,
            neginf=0.0
        )

        # Apply limits
        ch = np.clip(ch, mins, maxs)

        # =================================================
        # Adjust to exactly 100%
        # =================================================

        total = ch.sum()

        if total <= 0:
            ch = mins.copy()

        # If current total is below 100,
        # distribute remaining amount according to available room.
        for _ in range(200):

            total = ch.sum()
            difference = 100.0 - total

            if abs(difference) < 1e-7:
                break

            if difference > 0:

                room = maxs - ch

                available = room > 1e-10

                if not np.any(available):
                    break

                room_sum = room[available].sum()

                if room_sum <= 0:
                    break

                ch[available] += (
                    room[available] / room_sum
                ) * difference

            else:

                removable = ch - mins

                available = removable > 1e-10

                if not np.any(available):
                    break

                removable_sum = removable[available].sum()

                if removable_sum <= 0:
                    break

                amount = -difference

                ch[available] -= (
                    removable[available] / removable_sum
                ) * amount

            ch = np.clip(ch, mins, maxs)

        # Final safety clipping
        ch = np.clip(ch, mins, maxs)

        # Tiny numerical correction
        difference = 100.0 - ch.sum()

        if abs(difference) > 1e-6:

            if difference > 0:

                room = maxs - ch
                idx = np.argmax(room)

                if room[idx] >= difference:
                    ch[idx] += difference

            else:

                removable = ch - mins
                idx = np.argmax(removable)

                if removable[idx] >= abs(difference):
                    ch[idx] -= abs(difference)

        return ch

    # =====================================================
    # CALCULATE NUTRIENTS AND COST
    # =====================================================

    def calculate(ch):

        nutrients = {
            key: 0.0
            for key in nutrient_keys
        }

        total_cost = 0.0

        for i, inclusion in enumerate(ch):

            if inclusion <= 0:
                continue

            ing = ingredients[i]

            # Cost
            total_cost += (
                inclusion *
                float(ing.cost)
            ) / 100.0

            # Nutrients
            for nutrient in nutrient_keys:

                value = getattr(
                    ing,
                    nutrient,
                    0
                )

                try:
                    value = float(value or 0)
                except (TypeError, ValueError):
                    value = 0.0

                nutrients[nutrient] += (
                    inclusion *
                    value
                ) / 100.0

        return nutrients, total_cost

    # =====================================================
    # FITNESS FUNCTION
    # =====================================================

    def fitness(ch):

        nutrients, total_cost = calculate(ch)

        feasible = True
        penalty = 0.0
        violations = []

        for nutrient in nutrient_keys:

            achieved = nutrients[nutrient]

            min_req = getattr(
                req,
                f"{nutrient}_min",
                None
            )

            max_req = getattr(
                req,
                f"{nutrient}_max",
                None
            )

            # ---------------------------------------------
            # MINIMUM
            # ---------------------------------------------

            if min_req is not None:

                try:
                    min_req = float(min_req)
                except (TypeError, ValueError):
                    min_req = None

            if (
                min_req is not None
                and min_req > 0
                and achieved < min_req
            ):

                feasible = False

                difference = min_req - achieved

                penalty += (
                    difference *
                    penalty_factor
                )

                violations.append(
                    f"{nutrient}: "
                    f"{achieved:.3f} < "
                    f"{min_req:.3f}"
                )

            # ---------------------------------------------
            # MAXIMUM
            # ---------------------------------------------

            if max_req is not None:

                try:
                    max_req = float(max_req)
                except (TypeError, ValueError):
                    max_req = None

            if (
                max_req is not None
                and max_req > 0
                and achieved > max_req
            ):

                feasible = False

                difference = achieved - max_req

                penalty += (
                    difference *
                    penalty_factor
                )

                violations.append(
                    f"{nutrient}: "
                    f"{achieved:.3f} > "
                    f"{max_req:.3f}"
                )

        # =================================================
        # FINAL SCORE
        # =================================================

        score = total_cost

        if not feasible:
            score += penalty

        return (
            feasible,
            score,
            nutrients,
            total_cost,
            violations
        )

    # =====================================================
    # CREATE RANDOM INDIVIDUAL
    # =====================================================
    #
    # NO INGREDIENT NAMES HERE.
    #
    # Every ingredient gets a random value between its
    # Excel/database MIN and MAX.
    # =====================================================

    def create_individual():

        ch = np.array([
            random.uniform(
                mins[i],
                maxs[i]
            )
            for i in range(n)
        ])

        return repair(ch)

    # =====================================================
    # INITIAL POPULATION
    # =====================================================

    population = [
        create_individual()
        for _ in range(population_size)
    ]

    best_solution = None
    best_feasible_solution = None
    convergence = []

    # =====================================================
    # TOURNAMENT SELECTION
    # =====================================================

    def select_parent(scored):

        candidates = random.sample(
            scored,
            min(7, len(scored))
        )

        candidates.sort(
            key=lambda x: (
                not x["feasible"],
                x["score"]
            )
        )

        return candidates[0]["chromosome"]

    # =====================================================
    # CROSSOVER
    # =====================================================

    def crossover(parent1, parent2):

        alpha = np.random.random(n)

        child = (
            alpha * parent1
            +
            (1.0 - alpha) * parent2
        )

        return repair(child)

    # =====================================================
    # EVOLUTION
    # =====================================================

    for generation in range(generations):

        scored = []

        for chromosome in population:

            (
                feasible,
                score,
                nutrients,
                cost,
                violations
            ) = fitness(chromosome)

            item = {
                "chromosome": chromosome,
                "feasible": feasible,
                "score": score,
                "nutrients": nutrients,
                "cost": cost,
                "violations": violations
            }

            scored.append(item)

            # Keep best feasible solution separately
            if feasible:

                if (
                    best_feasible_solution is None
                    or
                    cost <
                    best_feasible_solution["cost"]
                ):
                    best_feasible_solution = item

        # -------------------------------------------------
        # Sort
        # -------------------------------------------------

        scored.sort(
            key=lambda x: (
                not x["feasible"],
                x["score"]
            )
        )

        best = scored[0]

        convergence.append(
            round(float(best["cost"]), 4)
        )

        # -------------------------------------------------
        # Print progress
        # -------------------------------------------------
        
        if generation % 50 == 0:

            print(
                f"\nGen {generation} | "
                f"Cost={best['cost']:.4f} | "
                f"Feasible={best['feasible']} | "
                f"Violations={len(best['violations'])}"
            )

            if best["violations"]:
                for violation in best["violations"]:
                    print("   ->", violation)


        # -------------------------------------------------
        # Elitism
        # -------------------------------------------------

        elites = scored[
            :min(elite_size, len(scored))
        ]

        new_population = [
            elite["chromosome"].copy()
            for elite in elites
        ]

        # -------------------------------------------------
        # Generate next population
        # -------------------------------------------------

        while len(new_population) < population_size:

            parent1 = select_parent(scored)
            parent2 = select_parent(scored)

            child = crossover(
                parent1,
                parent2
            )

            # Mutation
            if random.random() < mutation_rate:

                # Mutate several genes occasionally
                mutation_count = max(
                    1,
                    int(n * 0.03)
                )

                indexes = np.random.choice(
                    n,
                    size=min(mutation_count, n),
                    replace=False
                )

                for idx in indexes:

                    span = (
                        maxs[idx] -
                        mins[idx]
                    )

                    if span > 0:

                        child[idx] += random.uniform(
                            -0.10 * span,
                            0.10 * span
                        )

            child = repair(child)

            new_population.append(child)

        population = new_population

    # =====================================================
    # FINAL SOLUTION
    # =====================================================
    #
    # IMPORTANT:
    # Only a truly feasible solution is accepted.
    # =====================================================

    if best_feasible_solution is None:

        # Find the closest solution only for diagnostic
        # information. It is NOT returned as feasible.

        diagnostic = scored[0]

        return {
            "success": False,
            "feasible": False,
            "error": (
                "No feasible solution found by the genetic "
                "algorithm under the current ingredient "
                "and nutrient constraints."
            ),
            "achieved": {
                k: round(
                    float(v),
                    4
                )
                for k, v in diagnostic["nutrients"].items()
            },
            "violations": diagnostic["violations"],
            "required_min": {
                k: getattr(
                    req,
                    f"{k}_min",
                    None
                )
                for k in nutrient_keys
            },
            "required_max": {
                k: getattr(
                    req,
                    f"{k}_max",
                    None
                )
                for k in nutrient_keys
            },
            "convergence": convergence
        }

    final = best_feasible_solution

    # =====================================================
    # FINAL INDEPENDENT VALIDATION
    # =====================================================

    final_chromosome = repair(
        final["chromosome"]
    )

    (
        final_feasible,
        final_score,
        final_nutrients,
        final_cost,
        final_violations
    ) = fitness(final_chromosome)

    # Never trust the GA flag alone
    if not final_feasible:

        return {
            "success": False,
            "feasible": False,
            "error": (
                "Final solution failed independent "
                "feasibility validation."
            ),
            "achieved": {
                k: round(
                    float(v),
                    4
                )
                for k, v in final_nutrients.items()
            },
            "violations": final_violations
        }

    # =====================================================
    # BUILD INGREDIENT RESULTS
    # =====================================================

    ingredient_results = []

    for i, inclusion in enumerate(
        final_chromosome
    ):

        if inclusion > 0.0001:

            ingredient_results.append({

                "name":
                    ingredients[i].name,

                "inclusion":
                    round(
                        float(inclusion),
                        4
                    ),

                "cost":
                    round(
                        (
                            inclusion *
                            float(ingredients[i].cost)
                        ) / 100.0,
                        4
                    )
            })

    # =====================================================
    # FINAL TOTAL CHECK
    # =====================================================

    formula_total = float(
        final_chromosome.sum()
    )

    print("\n" + "=" * 70)
    print("FEASIBLE SOLUTION FOUND")
    print("=" * 70)

    print(
        f"Formula total: "
        f"{formula_total:.6f}%"
    )

    print(
        f"Total cost: "
        f"{final_cost:.4f}"
    )

    print("\nNutrient validation:")

    for nutrient in nutrient_keys:

        achieved = final_nutrients[nutrient]

        min_req = getattr(
            req,
            f"{nutrient}_min",
            None
        )

        max_req = getattr(
            req,
            f"{nutrient}_max",
            None
        )

        print(
            f"{nutrient:22s} "
            f"Achieved={achieved:.4f} "
            f"Min={min_req} "
            f"Max={max_req}"
        )

    # =====================================================
    # RETURN
    # =====================================================

    return {

        "success": True,

        "feasible": True,

        "ingredients":
            ingredient_results,

        "total_cost":
            round(
                float(final_cost),
                4
            ),

        "formula_total":
            round(
                formula_total,
                6
            ),

        "achieved": {
            k: round(
                float(v),
                4
            )
            for k, v in final_nutrients.items()
        },

        "required_min": {
            k: getattr(
                req,
                f"{k}_min",
                None
            )
            for k in nutrient_keys
        },

        "required_max": {
            k: getattr(
                req,
                f"{k}_max",
                None
            )
            for k in nutrient_keys
        },

        "violations": [],

        "convergence":
            convergence
    }


# =========================================================
# SAVE FORMULA
# =========================================================

def save_feed_formula(
    user,
    animal_type,
    life_stage,
    result
):

    # NEVER save an infeasible result
    if not result.get("success", False):
        return None

    if not result.get("feasible", False):
        return None

    req = NutrientRequirement.objects.filter(
        animal_type__iexact=animal_type,
        life_stage__iexact=life_stage
    ).first()

    if not req:
        return None

    formula = FeedFormula.objects.create(
        user=user,
        requirement=req,
        animal_type=animal_type,
        life_stage=life_stage,
        total_cost=result["total_cost"]
    )

    for item in result["ingredients"]:

        ing = Ingredient.objects.filter(
            name__iexact=item["name"]
        ).first()

        if ing:

            FeedFormulaItem.objects.create(
                formula=formula,
                ingredient=ing,
                inclusion_percent=item["inclusion"],
                cost=item["cost"]
            )

    return formula

