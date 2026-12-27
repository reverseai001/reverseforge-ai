namespace ReverseForge.Fixtures;
public static class ScoreFixture
{
    public static int Bonus(int score) => System.Math.Max(0, score) * 2 + 3;
}
