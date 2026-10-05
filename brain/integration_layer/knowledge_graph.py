"""
Knowledge Graph Memory System for Daniel AI

Enhances semantic memory with graph-based knowledge representation:
- Entity extraction and relationship mapping
- Graph-based memory queries
- Concept clustering
- Knowledge visualization

Uses NetworkX for graph operations.
"""

import logging
import json
import os
from typing import Dict, Any, List, Optional, Set, Tuple
from datetime import datetime
from collections import defaultdict

logger = logging.getLogger("knowledge_graph")

# Try to import graph libraries
try:
    import networkx as nx
    NETWORKX_AVAILABLE = True
except ImportError:
    NETWORKX_AVAILABLE = False
    logger.warning("NetworkX not installed. Install with: pip install networkx")

# Try to import visualization
try:
    import matplotlib.pyplot as plt
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False
    logger.warning("Matplotlib not available for graph visualization")


class KnowledgeGraph:
    """Graph-based knowledge representation"""
    
    def __init__(self, storage_path: str = "data/knowledge_graph.json"):
        self.storage_path = storage_path
        if not NETWORKX_AVAILABLE:
            self.graph = None
            logger.error("NetworkX not available - knowledge graph disabled")
        else:
            self.graph = nx.MultiDiGraph()
            self.load()
    
    def add_entity(self, entity: str, entity_type: str = "concept", metadata: Optional[Dict] = None) -> bool:
        """Add an entity (node) to the graph"""
        if self.graph is None:
            return False
        
        try:
            if metadata is None:
                metadata = {}
            
            metadata.update({
                'type': entity_type,
                'added_at': datetime.now().isoformat(),
                'access_count': 0
            })
            
            self.graph.add_node(entity, **metadata)
            return True
        
        except Exception as e:
            logger.error(f"Error adding entity: {e}")
            return False
    
    def add_relationship(self, source: str, target: str, relationship: str, metadata: Optional[Dict] = None) -> bool:
        """Add a relationship (edge) between entities"""
        if self.graph is None:
            return False
        
        try:
            # Ensure nodes exist
            if not self.graph.has_node(source):
                self.add_entity(source)
            if not self.graph.has_node(target):
                self.add_entity(target)
            
            if metadata is None:
                metadata = {}
            
            metadata.update({
                'relation': relationship,
                'created_at': datetime.now().isoformat(),
                'strength': metadata.get('strength', 1.0)
            })
            
            self.graph.add_edge(source, target, **metadata)
            return True
        
        except Exception as e:
            logger.error(f"Error adding relationship: {e}")
            return False
    
    def get_related_entities(self, entity: str, relationship: Optional[str] = None, max_depth: int = 1) -> List[Dict[str, Any]]:
        """Get entities related to a given entity"""
        if self.graph is None or not self.graph.has_node(entity):
            return []
        
        try:
            related = []
            
            if max_depth == 1:
                # Direct neighbors
                for neighbor in self.graph.neighbors(entity):
                    edges = self.graph.get_edge_data(entity, neighbor)
                    for edge_key, edge_data in edges.items():
                        if relationship is None or edge_data.get('relation') == relationship:
                            related.append({
                                'entity': neighbor,
                                'relationship': edge_data.get('relation'),
                                'strength': edge_data.get('strength', 1.0),
                                'metadata': self.graph.nodes[neighbor]
                            })
            else:
                # Multi-hop traversal
                visited = set()
                queue = [(entity, 0)]
                
                while queue:
                    current, depth = queue.pop(0)
                    if depth >= max_depth or current in visited:
                        continue
                    
                    visited.add(current)
                    
                    for neighbor in self.graph.neighbors(current):
                        if neighbor not in visited:
                            edges = self.graph.get_edge_data(current, neighbor)
                            for edge_key, edge_data in edges.items():
                                if relationship is None or edge_data.get('relation') == relationship:
                                    related.append({
                                        'entity': neighbor,
                                        'relationship': edge_data.get('relation'),
                                        'depth': depth + 1,
                                        'path_from': current,
                                        'metadata': self.graph.nodes[neighbor]
                                    })
                            queue.append((neighbor, depth + 1))
            
            return related
        
        except Exception as e:
            logger.error(f"Error getting related entities: {e}")
            return []
    
    def find_path(self, source: str, target: str) -> Optional[List[str]]:
        """Find shortest path between two entities"""
        if self.graph is None:
            return None
        
        try:
            if not self.graph.has_node(source) or not self.graph.has_node(target):
                return None
            
            path = nx.shortest_path(self.graph, source, target)
            return path
        
        except nx.NetworkXNoPath:
            return None
        except Exception as e:
            logger.error(f"Error finding path: {e}")
            return None
    
    def get_clusters(self, min_cluster_size: int = 3) -> List[List[str]]:
        """Find clusters of related concepts"""
        if self.graph is None:
            return []
        
        try:
            # Convert to undirected for clustering
            undirected = self.graph.to_undirected()
            
            # Find connected components
            components = list(nx.connected_components(undirected))
            
            # Filter by size
            clusters = [list(comp) for comp in components if len(comp) >= min_cluster_size]
            
            return clusters
        
        except Exception as e:
            logger.error(f"Error getting clusters: {e}")
            return []
    
    def get_important_entities(self, top_n: int = 10) -> List[Tuple[str, float]]:
        """Get most important entities using PageRank"""
        if self.graph is None:
            return []
        
        try:
            pagerank = nx.pagerank(self.graph)
            sorted_entities = sorted(pagerank.items(), key=lambda x: x[1], reverse=True)
            return sorted_entities[:top_n]
        
        except Exception as e:
            logger.error(f"Error calculating importance: {e}")
            return []
    
    def search_entities(self, query: str, entity_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """Search for entities by name or type"""
        if self.graph is None:
            return []
        
        results = []
        query_lower = query.lower()
        
        for node, data in self.graph.nodes(data=True):
            if query_lower in node.lower():
                if entity_type is None or data.get('type') == entity_type:
                    results.append({
                        'entity': node,
                        'type': data.get('type'),
                        'metadata': data
                    })
        
        return results
    
    def get_stats(self) -> Dict[str, Any]:
        """Get graph statistics"""
        if self.graph is None:
            return {"error": "Graph not initialized"}
        
        try:
            return {
                'total_entities': self.graph.number_of_nodes(),
                'total_relationships': self.graph.number_of_edges(),
                'entity_types': self._count_entity_types(),
                'relationship_types': self._count_relationship_types(),
                'avg_connections': sum(dict(self.graph.degree()).values()) / max(self.graph.number_of_nodes(), 1),
                'clusters': len(self.get_clusters())
            }
        
        except Exception as e:
            logger.error(f"Error getting stats: {e}")
            return {"error": str(e)}
    
    def _count_entity_types(self) -> Dict[str, int]:
        """Count entities by type"""
        type_counts = defaultdict(int)
        for node, data in self.graph.nodes(data=True):
            entity_type = data.get('type', 'unknown')
            type_counts[entity_type] += 1
        return dict(type_counts)
    
    def _count_relationship_types(self) -> Dict[str, int]:
        """Count relationships by type"""
        rel_counts = defaultdict(int)
        for u, v, data in self.graph.edges(data=True):
            rel_type = data.get('relation', 'unknown')
            rel_counts[rel_type] += 1
        return dict(rel_counts)
    
    def save(self) -> bool:
        """Save graph to JSON"""
        if self.graph is None:
            return False
        
        try:
            os.makedirs(os.path.dirname(self.storage_path), exist_ok=True)
            
            # Convert graph to JSON-serializable format
            data = {
                'nodes': [
                    {'id': node, **attrs}
                    for node, attrs in self.graph.nodes(data=True)
                ],
                'edges': [
                    {'source': u, 'target': v, **attrs}
                    for u, v, attrs in self.graph.edges(data=True)
                ]
            }
            
            with open(self.storage_path, 'w') as f:
                json.dump(data, f, indent=2)
            
            return True
        
        except Exception as e:
            logger.error(f"Error saving graph: {e}")
            return False
    
    def load(self) -> bool:
        """Load graph from JSON"""
        if not NETWORKX_AVAILABLE:
            return False
        
        try:
            if not os.path.exists(self.storage_path):
                return True  # Empty graph is valid
            
            with open(self.storage_path, 'r') as f:
                data = json.load(f)
            
            # Reconstruct graph
            self.graph = nx.MultiDiGraph()
            
            for node_data in data.get('nodes', []):
                node_id = node_data.pop('id')
                self.graph.add_node(node_id, **node_data)
            
            for edge_data in data.get('edges', []):
                source = edge_data.pop('source')
                target = edge_data.pop('target')
                self.graph.add_edge(source, target, **edge_data)
            
            return True
        
        except Exception as e:
            logger.error(f"Error loading graph: {e}")
            return False
    
    def visualize(self, output_path: str = "knowledge_graph.png", max_nodes: int = 50) -> bool:
        """Visualize the knowledge graph"""
        if self.graph is None or not MATPLOTLIB_AVAILABLE:
            return False
        
        try:
            # Limit nodes for readability
            if self.graph.number_of_nodes() > max_nodes:
                # Get most important nodes
                important = self.get_important_entities(top_n=max_nodes)
                subgraph = self.graph.subgraph([node for node, _ in important])
            else:
                subgraph = self.graph
            
            plt.figure(figsize=(12, 8))
            pos = nx.spring_layout(subgraph)
            
            # Draw nodes
            nx.draw_networkx_nodes(subgraph, pos, node_size=500, node_color='lightblue')
            
            # Draw edges
            nx.draw_networkx_edges(subgraph, pos, alpha=0.5, arrows=True)
            
            # Draw labels
            nx.draw_networkx_labels(subgraph, pos, font_size=8)
            
            plt.title("Knowledge Graph")
            plt.axis('off')
            plt.tight_layout()
            plt.savefig(output_path, dpi=150, bbox_inches='tight')
            plt.close()
            
            return True
        
        except Exception as e:
            logger.error(f"Error visualizing graph: {e}")
            return False


# Tool functions

# Global knowledge graph instance
_global_kg = None

def _get_knowledge_graph() -> KnowledgeGraph:
    """Get or create global knowledge graph instance"""
    global _global_kg
    if _global_kg is None:
        _global_kg = KnowledgeGraph()
    return _global_kg


def add_knowledge_tool(entity1: str, relationship: str, entity2: str, entity1_type: str = "concept", entity2_type: str = "concept") -> Dict[str, Any]:
    """
    Add knowledge to the graph
    
    Args:
        entity1: First entity (e.g., "Python")
        relationship: Type of relationship (e.g., "is_a", "relates_to", "used_for")
        entity2: Second entity (e.g., "programming language")
        entity1_type: Type of first entity
        entity2_type: Type of second entity
    
    Returns:
        Dict with result
    """
    if not NETWORKX_AVAILABLE:
        return {"error": "NetworkX not installed"}
    
    try:
        kg = _get_knowledge_graph()
        kg.add_entity(entity1, entity1_type)
        kg.add_entity(entity2, entity2_type)
        kg.add_relationship(entity1, entity2, relationship)
        kg.save()
        
        return {
            "success": True,
            "entity1": entity1,
            "relationship": relationship,
            "entity2": entity2,
            "timestamp": datetime.now().isoformat()
        }
    
    except Exception as e:
        return {"error": str(e)}


def query_knowledge_tool(entity: str, max_depth: int = 1) -> Dict[str, Any]:
    """
    Query knowledge graph for related information
    
    Args:
        entity: Entity to query
        max_depth: How many relationship hops to explore
    
    Returns:
        Dict with related entities and relationships
    """
    if not NETWORKX_AVAILABLE:
        return {"error": "NetworkX not installed"}
    
    try:
        kg = _get_knowledge_graph()
        related = kg.get_related_entities(entity, max_depth=max_depth)
        
        return {
            "entity": entity,
            "related_count": len(related),
            "related": related,
            "timestamp": datetime.now().isoformat()
        }
    
    except Exception as e:
        return {"error": str(e)}


def find_connection_tool(entity1: str, entity2: str) -> Dict[str, Any]:
    """
    Find connection path between two entities
    
    Args:
        entity1: First entity
        entity2: Second entity
    
    Returns:
        Dict with connection path
    """
    if not NETWORKX_AVAILABLE:
        return {"error": "NetworkX not installed"}
    
    try:
        kg = _get_knowledge_graph()
        path = kg.find_path(entity1, entity2)
        
        if path:
            return {
                "found": True,
                "path": path,
                "steps": len(path) - 1,
                "timestamp": datetime.now().isoformat()
            }
        else:
            return {
                "found": False,
                "message": f"No connection found between {entity1} and {entity2}"
            }
    
    except Exception as e:
        return {"error": str(e)}


def knowledge_stats_tool() -> Dict[str, Any]:
    """
    Get knowledge graph statistics
    
    Returns:
        Dict with graph stats
    """
    if not NETWORKX_AVAILABLE:
        return {"error": "NetworkX not installed"}
    
    try:
        kg = _get_knowledge_graph()
        stats = kg.get_stats()
        important = kg.get_important_entities(top_n=5)
        
        stats['top_entities'] = [
            {'entity': entity, 'importance': score}
            for entity, score in important
        ]
        
        return stats
    
    except Exception as e:
        return {"error": str(e)}


def is_knowledge_graph_available() -> bool:
    """Check if knowledge graph is available"""
    return NETWORKX_AVAILABLE
