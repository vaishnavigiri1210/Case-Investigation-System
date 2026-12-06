
/**no work now
 * POLICE CASE INTELLIGENCE SYSTEM
 * VISUAL EDGE BUNDLING MODULE
 *
 * Geometric edge bundling for Cytoscape.js
 *
 * Preserves:
 * - Original node IDs
 * - Original edge IDs
 * - Source and target
 * - link_id
 * - Edge data
 * - Existing click handlers
 * - Existing node positions
 */

export function applyEdgeBundling(cy) {

    if (!cy || cy.destroyed()) {
        return {
            success: false,
            reason: "Invalid Cytoscape instance"
        };
    }

    const edges = cy.edges();

    if (edges.length < 2) {
        return {
            success: true,
            totalEdges: edges.length,
            bundledEdges: 0,
            groups: 0
        };
    }

    // =========================================
    // CONFIGURATION
    // =========================================

    const CELL_SIZE = 420;

    const ANGLE_BUCKET = 45;

    const MIN_GROUP_SIZE = 2;

    const MAX_DISTANCE = 115;

    const MIN_DISTANCE = 10;

    const groups = new Map();

    // =========================================
    // HELPER: NORMALIZE ANGLE
    // =========================================

    function normalizeAngle(angle) {

        while (angle < 0) {
            angle += Math.PI;
        }

        while (angle >= Math.PI) {
            angle -= Math.PI;
        }

        return angle;
    }

    // =========================================
    // STEP 1: COLLECT EDGE GEOMETRY
    // =========================================

    edges.forEach(edge => {

        const source = edge.source().position();

        const target = edge.target().position();

        const dx = target.x - source.x;

        const dy = target.y - source.y;

        const length = Math.hypot(dx, dy);

        if (length < 1) return;

        const midpoint = {

            x: (source.x + target.x) / 2,

            y: (source.y + target.y) / 2

        };

        const angle = normalizeAngle(
            Math.atan2(dy, dx)
        );

        const angleDegrees =
            angle * 180 / Math.PI;

        const angleGroup = Math.floor(
            angleDegrees / ANGLE_BUCKET
        );

        const cellX = Math.floor(
            midpoint.x / CELL_SIZE
        );

        const cellY = Math.floor(
            midpoint.y / CELL_SIZE
        );

        const groupKey = [
            cellX,
            cellY,
            angleGroup
        ].join(":");

        if (!groups.has(groupKey)) {
            groups.set(groupKey, []);
        }

        groups.get(groupKey).push({

            edge,

            source,

            target,

            midpoint,

            dx,

            dy,

            length

        });

    });

    // =========================================
    // STEP 2: APPLY COMMON CONTROL POINTS
    // =========================================

    let bundledEdges = 0;

    let bundledGroups = 0;

    let processedGroups = 0;

    cy.batch(() => {

        groups.forEach(group => {

            if (group.length < MIN_GROUP_SIZE) {
                return;
            }

            processedGroups++;

            // Find the shared centre of this group.

            const center = {

                x: group.reduce(
                    (sum, item) =>
                        sum + item.midpoint.x,
                    0
                ) / group.length,

                y: group.reduce(
                    (sum, item) =>
                        sum + item.midpoint.y,
                    0
                ) / group.length

            };

            let groupBundled = 0;

            group.forEach(item => {

                const {
                    edge,
                    source,
                    target,
                    dx,
                    dy,
                    length
                } = item;

                // Perpendicular unit vector.

                const normalX = -dy / length;

                const normalY = dx / length;

                // Common control point:
                // move slightly towards group centre.

                const controlX =
                    item.midpoint.x +
                    (center.x - item.midpoint.x) * 0.85;

                const controlY =
                    item.midpoint.y +
                    (center.y - item.midpoint.y) * 0.85;

                // Projection of control point
                // along the edge.

                const weight = (

                    (controlX - source.x) * dx +
                    (controlY - source.y) * dy

                ) / (length * length);

                // Perpendicular displacement.

                let distance = (

                    (controlX - source.x) * normalX +
                    (controlY - source.y) * normalY

                );

                // If the calculated point lies almost
                // on the original edge, introduce a
                // small consistent curvature.

                if (Math.abs(distance) < MIN_DISTANCE) {

                    const side =
                        (processedGroups % 2 === 0)
                            ? 1
                            : -1;

                    distance = side * MIN_DISTANCE;

                }

                // Limit excessive curves.

                distance = Math.max(
                    -MAX_DISTANCE,
                    Math.min(
                        MAX_DISTANCE,
                        distance
                    )
                );

                // Keep the control point inside
                // a reasonable section of the edge.

                const safeWeight = Math.max(
                    0.15,
                    Math.min(0.85, weight)
                );

                // Change only visual edge geometry.

                edge.style({

                    "curve-style": "unbundled-bezier",

                    "control-point-distances": distance,

                    "control-point-weights": safeWeight

                });

                bundledEdges++;

                groupBundled++;

            });

            if (groupBundled >= MIN_GROUP_SIZE) {
                bundledGroups++;
            }

        });

    });

    const result = {

        success: true,

        totalEdges: edges.length,

        bundledEdges,

        groups: bundledGroups,

        candidateGroups: processedGroups

    };

    console.info(
        "[Police Network Edge Bundling]",
        result
    );

    return result;

}
